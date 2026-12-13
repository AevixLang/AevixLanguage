#pragma once

#include "ast.hpp"
#include "builtin_sum.hpp"
#include "lexer.hpp"
#include <algorithm>
#include <map>
#include <set>

namespace aevix {

// Frontend inference supplies explicit arguments to the existing
// monomorphizer. It never uses result context or implicit conversions to
// guess a type, and the specialized call still goes through normal sema.
class GenericCallInference {
public:
    explicit GenericCallInference(const Program& program) {
        for (const auto& stmt : program.body) {
            if (const auto* f = std::get_if<FuncDecl>(&stmt->node))
                register_function(*f);
            if (const auto* s = std::get_if<StructDecl>(&stmt->node)) {
                if (s->type_parameters.empty()) {
                    for (const auto& field : s->fields) fields_[s->name][field.name] = field.var_type;
                } else {
                    generic_records_.insert(s->name);
                }
            }
        }
        scopes_.emplace_back();
    }

    void register_function(const FuncDecl& fn) {
        functions_.emplace(fn.name, Function{fn.params, fn.type_parameters, fn.return_type});
    }

    void statement(const StmtPtr& stmt) {
        if (!stmt) return;
        auto& n = stmt->node;
        if (auto* l = std::get_if<Let>(&n)) {
            const auto guessed = expression(l->value);
            scopes_.back()[l->name] = l->var_type.value_or(guessed);
        } else if (auto* f = std::get_if<FuncDecl>(&n)) {
            scope([&] {
                for (const auto& p : f->params) scopes_.back()[p.name] = p.var_type.value_or("");
                statements(f->body);
            });
        } else if (auto* i = std::get_if<If>(&n)) {
            expression(i->condition);
            scope([&] { statements(i->then_body); });
            if (i->else_body) scope([&] { statements(*i->else_body); });
        } else if (auto* w = std::get_if<While>(&n)) {
            expression(w->condition);
            scope([&] { statements(w->body); });
        } else if (auto* f = std::get_if<For>(&n)) {
            scope([&] {
                if (f->init) statement(*f->init);
                if (f->condition) expression(*f->condition);
                scope([&] { statements(f->body); });
                if (f->step) statement(*f->step);
            });
        } else if (auto* f = std::get_if<ForIn>(&n)) {
            const auto item = array_item(expression(f->iterable));
            scope([&] { scopes_.back()[f->var] = item; statements(f->body); });
        } else if (auto* h = std::get_if<Hot>(&n)) {
            scope([&] { statements(h->body); });
        } else if (auto* e = std::get_if<Epoch>(&n)) {
            scope([&] { statements(e->body); });
        } else if (auto* a = std::get_if<Assign>(&n)) {
            expression(a->target);
            expression(a->value);
        } else if (auto* r = std::get_if<Return>(&n)) {
            if (r->value) expression(*r->value);
        } else if (auto* p = std::get_if<Print>(&n)) {
            for (const auto& arg : p->args) expression(arg);
        } else if (auto* m = std::get_if<Match>(&n)) {
            expression(m->scrutinee);
            for (const auto& c : m->cases) scope([&] {
                shadow_pattern(c.value);
                statements(c.body);
            });
            if (m->default_body) scope([&] { statements(*m->default_body); });
        } else if (auto* d = std::get_if<Defer>(&n)) {
            expression(d->call);
        } else if (auto* e = std::get_if<Expr>(&n)) {
            expression_node(*e);
        }
    }

private:
    struct Function {
        std::vector<Param> params;
        std::vector<std::string> type_parameters;
        std::optional<std::string> returned;
    };
    std::map<std::string, Function> functions_;
    std::set<std::string> generic_records_;
    std::map<std::string, std::map<std::string, std::string>> fields_;
    std::vector<std::map<std::string, std::string>> scopes_;

    template<class Body>
    void scope(Body body) {
        scopes_.emplace_back();
        body();
        scopes_.pop_back();
    }

    void statements(const std::vector<StmtPtr>& items) {
        for (const auto& stmt : items) statement(stmt);
    }

    static std::string array_item(const std::string& type) {
        const auto left = type.find('[');
        if (left == std::string::npos || type.back() != ']' || type.find('<') != std::string::npos)
            return "";
        return type.substr(0, left);
    }

    void shadow_pattern(const ExprPtr& value) {
        if (!value) return;
        const auto* call = std::get_if<Call>(&value->node);
        if (!call || call->args.size() != 1) return;
        if (const auto* var = std::get_if<Variable>(&call->args[0]->node))
            scopes_.back()[var->name] = "";
    }

    std::string variable(const std::string& name) const {
        for (auto it = scopes_.rbegin(); it != scopes_.rend(); ++it) {
            const auto found = it->find(name);
            if (found != it->end()) return found->second;
        }
        return "";
    }

    static std::string substitute_return(const std::string& type,
                                         const std::map<std::string, std::string>& bindings) {
        if (auto application = read_applied_type(type)) {
            for (auto& arg : application->arguments) arg = substitute_return(arg, bindings);
            return application->spelling();
        }
        if (const auto found = bindings.find(type); found != bindings.end()) return found->second;
        const auto item = array_item(type);
        if (!item.empty()) {
            if (const auto found = bindings.find(item); found != bindings.end())
                return found->second + type.substr(item.size());
        }
        return type;
    }

    std::string call_type(Call& call, const Expr& node) {
        std::vector<std::string> actual;
        for (const auto& arg : call.args) actual.push_back(expression(arg));
        auto explicit_args = read_applied_type(call.callee);
        const auto candidate = functions_.find(explicit_args ? explicit_args->kind : call.callee);
        if (candidate == functions_.end()) return "";
        const auto& fn = candidate->second;
        const auto returned = fn.returned.value_or("");
        if (fn.type_parameters.empty()) return returned;
        std::map<std::string, std::string> bindings;

        if (explicit_args) {
            if (explicit_args->arguments.size() != fn.type_parameters.size()) return "";
            for (std::size_t i = 0; i < fn.type_parameters.size(); ++i)
                bindings.emplace(fn.type_parameters[i], explicit_args->arguments[i]);
            return substitute_return(returned, bindings);
        }

        const auto fail = [&](const std::string& detail) {
            throw SourceError("cannot infer generic arguments for " + call.callee +
                              ": " + detail + "; supply explicit <...>", node.line, node.col);
        };
        if (actual.size() != fn.params.size()) fail("wrong number of arguments");
        const auto bind = [&](const std::string& name, const std::string& value) {
            if (value.empty() || value.find_first_of("<>[]") != std::string::npos) return;
            if (std::find(fn.type_parameters.begin(), fn.type_parameters.end(), name) ==
                    fn.type_parameters.end()) return;
            const auto [it, inserted] = bindings.emplace(name, value);
            if (!inserted && it->second != value)
                fail("conflicting types " + it->second + " and " + value + " for " + name);
        };
        for (std::size_t i = 0; i < actual.size(); ++i) {
            auto name = fn.params[i].var_type.value_or("");
            const auto& value = actual[i];
            if (const auto shape = read_applied_type(name)) {
                // Inference can inspect a single matching nominal application,
                // but must not infer from layout, a different constructor, or
                // a partially incompatible spelling with fixed arguments.
                if (!generic_records_.count(shape->kind)) continue;
                const auto concrete = read_applied_type(value);
                if (!concrete || concrete->kind != shape->kind ||
                    concrete->arguments.size() != shape->arguments.size()) continue;
                bool compatible = true;
                for (std::size_t j = 0; j < shape->arguments.size(); ++j) {
                    const auto& part = shape->arguments[j];
                    if (std::find(fn.type_parameters.begin(), fn.type_parameters.end(), part) ==
                            fn.type_parameters.end() && part != concrete->arguments[j]) {
                        compatible = false;
                        break;
                    }
                }
                if (!compatible) continue;
                for (std::size_t j = 0; j < shape->arguments.size(); ++j)
                    bind(shape->arguments[j], concrete->arguments[j]);
            } else if (name.size() >= 2 && name.compare(name.size() - 2, 2, "[]") == 0) {
                name.resize(name.size() - 2);
                bind(name, array_item(value));
            } else {
                bind(name, value);
            }
        }
        BuiltinSum application{call.callee, {}};
        for (const auto& parameter : fn.type_parameters) {
            const auto found = bindings.find(parameter);
            if (found == bindings.end()) fail("no concrete type for " + parameter);
            application.arguments.push_back(found->second);
        }
        call.callee = application.spelling();
        return substitute_return(returned, bindings);
    }

    std::string expression(const ExprPtr& expr) {
        return expr ? expression_node(*expr) : "";
    }

    std::string expression_node(Expr& expr) {
        auto& n = expr.node;
        if (const auto* var = std::get_if<Variable>(&n)) return variable(var->name);
        if (std::holds_alternative<Number>(n)) return "int";
        if (std::holds_alternative<FloatLit>(n)) return "float";
        if (std::holds_alternative<BoolLit>(n)) return "bool";
        if (std::holds_alternative<StringLit>(n)) return "string";
        if (auto* call = std::get_if<Call>(&n)) return call_type(*call, expr);
        if (auto* record = std::get_if<StructLiteral>(&n)) {
            for (const auto& arg : record->args) expression(arg);
            return record->name;
        }
        if (auto* member = std::get_if<MemberAccess>(&n)) {
            const auto owner = fields_.find(expression(member->object));
            if (owner == fields_.end()) return "";
            const auto found = owner->second.find(member->member);
            return found == owner->second.end() ? "" : found->second;
        }
        if (auto* array = std::get_if<ArrayLit>(&n)) {
            std::string item;
            bool same = true;
            for (std::size_t i = 0; i < array->elements.size(); ++i) {
                const auto t = expression(array->elements[i]);
                if (i == 0) item = t;
                else if (t != item) same = false;
            }
            return item.empty() || !same ? "" : item + "[]";
        }
        if (auto* alloc = std::get_if<NewExpr>(&n)) {
            expression(alloc->size);
            return alloc->base_type + "[]";
        }
        if (auto* index = std::get_if<Index>(&n)) {
            const auto type = array_item(expression(index->object));
            expression(index->index);
            return type;
        }
        if (auto* prop = std::get_if<Propagate>(&n)) {
            const auto source = read_builtin_sum(expression(prop->operand));
            return source && source->kind == "Result" ? source->arguments.front() : "";
        }
        if (auto* m = std::get_if<MatchExpr>(&n)) {
            expression(m->scrutinee);
            for (const auto& arm : m->cases) scope([&] {
                shadow_pattern(arm.value);
                expression(arm.body);
            });
            if (m->default_body) scope([&] { expression(*m->default_body); });
            return ""; // Do not infer the result from a subset of arms.
        }
        if (auto* minus = std::get_if<UnaryMinus>(&n)) return expression(minus->operand);
        if (auto* not_value = std::get_if<LogicalNot>(&n)) {
            expression(not_value->operand);
            return "bool";
        }
        auto binary = [&](const auto* op) {
            const auto left = expression(op->left);
            const auto right = expression(op->right);
            return left == right ? left : "";
        };
        if (auto* op = std::get_if<Add>(&n)) return binary(op);
        if (auto* op = std::get_if<Sub>(&n)) return binary(op);
        if (auto* op = std::get_if<Mul>(&n)) return binary(op);
        if (auto* op = std::get_if<Div>(&n)) return binary(op);
        if (auto* op = std::get_if<Mod>(&n)) return binary(op);
        if (auto* op = std::get_if<CmpOp>(&n)) { binary(op); return "bool"; }
        if (auto* op = std::get_if<And>(&n)) { binary(op); return "bool"; }
        if (auto* op = std::get_if<Or>(&n)) { binary(op); return "bool"; }
        return "";
    }
};

} // namespace aevix
