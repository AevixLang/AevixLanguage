#include "../formatter.hpp"
#include "../json_out.hpp"
#include <iostream>

int main() {
    using namespace aevix;
    const std::string source =
        "let selected=match(pick()){\n"
        "case Result.Err(reason)=>reason,\n"
        "case Result.Ok(Option.Some(value))=>value, // keep this leaf\n"
        "case Result.Ok(Option.None)=>0\n"
        "};\n";
    try {
        const auto program = Parser(Lexer(source).tokenize()).parse();
        const auto& decl = std::get<Let>(program.body.at(0)->node);
        const auto& outer = std::get<MatchExpr>(decl.value->node);
        if (std::get<Call>(outer.scrutinee->node).callee != "pick" || outer.cases.size() != 2)
            return 1;
        if (std::get<Call>(outer.cases[0].value->node).callee != "Result.Err")
            return 2;
        const auto& ok = std::get<Call>(outer.cases[1].value->node);
        const auto& hidden = std::get<Variable>(ok.args.at(0)->node).name;
        const auto& inner = std::get<MatchExpr>(outer.cases[1].body->node);
        if (ok.callee != "Result.Ok" || !hidden.starts_with("$MatchOption$") ||
            std::get<Variable>(inner.scrutinee->node).name != hidden || inner.cases.size() != 2)
            return 3;
        const auto& some = std::get<Call>(inner.cases[0].value->node);
        const auto& none = std::get<MemberAccess>(inner.cases[1].value->node);
        if (some.callee != "Option.Some" || std::get<Variable>(some.args.at(0)->node).name != "value" ||
            none.member != "None" || inner.cases[0].value->line != 3 || inner.cases[1].value->line != 4)
            return 4;
        if (JsonWriter::to_json(program).find("\"schemaVersion\": 9,") == std::string::npos)
            return 5;
        const auto formatted = format_source(source);
        if (formatted.find("case Result.Ok(Option.Some(value)) => value, // keep this leaf\n") == std::string::npos ||
            format_source(formatted) != formatted)
            return 6;
        try {
            (void)Lexer("let " + hidden + " = 1;").tokenize();
            return 7;
        } catch (const SourceError&) {}
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 8;
    }
    return 0;
}
