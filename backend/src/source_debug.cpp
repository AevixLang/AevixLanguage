#include "codegen.hpp"
#include <llvm/BinaryFormat/Dwarf.h>
#include <llvm/IR/DebugInfo.h>
#include <llvm/IR/DebugInfoMetadata.h>
#include <filesystem>

void CodeGenerator::enable_source_debug(std::vector<std::string> sources) {
    if (sos_mode_)
        throw std::runtime_error("source debugging cannot be combined with SOS");
    debug_sources_ = std::move(sources);
    debug_info_ = std::make_unique<llvm::DIBuilder>(*module);
    module->addModuleFlag(llvm::Module::Warning, "Debug Info Version", llvm::DEBUG_METADATA_VERSION);
    module->addModuleFlag(llvm::Module::Warning, "Dwarf Version", 4);
    // Use the debugger's existing C-family expression reader. Type names
    // and source locations are Aevix; expression syntax is the debugger's.
    debug_info_->createCompileUnit(llvm::dwarf::DW_LANG_C, debug_file(current_file),
                                  "Aevix", false, "", 0, "",
                                  llvm::DICompileUnit::FullDebug);
}

llvm::DIFile* CodeGenerator::debug_file(const std::string& source) {
    if (auto existing = debug_files_.find(source); existing != debug_files_.end())
        return existing->second;
    const auto file = std::filesystem::path(source);
    auto* entry = debug_info_->createFile(file.filename().string(), file.parent_path().string());
    debug_files_.emplace(source, entry);
    return entry;
}

void CodeGenerator::debug_function(llvm::Function* function, const std::string& display,
                                   const std::string& source, unsigned line) {
    builder->SetCurrentDebugLocation(llvm::DebugLoc{});
    auto* file = debug_file(source);
    auto* signature = debug_info_->createSubroutineType(debug_info_->getOrCreateTypeArray({}));
    auto* scope = debug_info_->createFunction(file, display, function->getName(),
                                             file, line, signature, line, llvm::DINode::FlagZero,
                                             llvm::DISubprogram::SPFlagDefinition);
    function->setSubprogram(scope);
    debug_scope_ = scope;
    debug_scope_depth_ = 0;
}

void CodeGenerator::debug_statement(const Stmt& statement) {
    const auto* block = builder->GetInsertBlock();
    if (!block || statement.line <= 0) return;
    auto* subprogram = block->getParent()->getSubprogram();
    if (!subprogram) return;
    auto* scope = debug_scope_ && debug_scope_->getSubprogram() == subprogram
        ? debug_scope_ : subprogram;
    auto* file = debug_file(debug_source_);
    llvm::DILocalScope* location_scope = scope;
    if (file != scope->getFile()) {
        auto [it, inserted] = debug_scopes_.try_emplace({scope, file}, nullptr);
        if (inserted) it->second = debug_info_->createLexicalBlockFile(scope, file, 0);
        location_scope = it->second;
    }
    builder->SetCurrentDebugLocation(llvm::DILocation::get(*context, statement.line,
                                                          std::max(0, statement.col), location_scope));
}

llvm::DIType* CodeGenerator::debug_scalar_type(const std::string& type_name, llvm::Type* ty) {
    unsigned encoding;
    if (type_name == "bool" && ty->isIntegerTy(1)) {
        encoding = llvm::dwarf::DW_ATE_boolean;
    } else if ((type_name == "float" || type_name == "f32" || type_name == "f64") &&
               ty->isFloatingPointTy()) {
        encoding = llvm::dwarf::DW_ATE_float;
    } else if ((type_name == "int" || type_name == "i8" || type_name == "i16" ||
                type_name == "i32" || type_name == "i64") && ty->isIntegerTy()) {
        encoding = llvm::dwarf::DW_ATE_signed;
    } else if ((type_name == "u8" || type_name == "u16" || type_name == "u32" ||
                type_name == "u64") && ty->isIntegerTy()) {
        encoding = llvm::dwarf::DW_ATE_unsigned;
    } else {
        return nullptr;
    }
    const auto bits = module->getDataLayout().getTypeAllocSizeInBits(ty).getFixedValue();
    return debug_info_->createBasicType(type_name, bits, encoding);
}

llvm::DIType* CodeGenerator::debug_record_type(const std::string& name, llvm::Type* ty,
                                               unsigned depth) {
    if (depth >= 16) return nullptr;
    if (const auto cached = debug_record_types_.find(name); cached != debug_record_types_.end())
        return cached->second;
    const auto found = struct_decls.find(name);
    const auto site = debug_record_sites_.find(name);
    auto* shape = llvm::dyn_cast<llvm::StructType>(ty);
    if (found == struct_decls.end() || site == debug_record_sites_.end() || !shape ||
        shape->getNumElements() == 0 || shape->getNumElements() > 16 ||
        shape->getNumElements() != found->second->fields.size()) return nullptr;

    std::vector<llvm::DIType*> member_types;
    for (unsigned i = 0; i < shape->getNumElements(); ++i) {
        const auto& member_name = found->second->fields[i].var_type;
        auto* member_shape = shape->getElementType(i);
        auto* member = debug_scalar_type(member_name, member_shape);
        if (!member && member_shape->isStructTy())
            member = debug_record_type(member_name, member_shape, depth + 1);
        if (!member) return nullptr; // Do not conceal unsupported fields.
        member_types.push_back(member);
    }
    const auto& layout = module->getDataLayout();
    const auto* offsets = layout.getStructLayout(shape);
    const auto bits = layout.getTypeAllocSizeInBits(ty).getFixedValue();
    const auto alignment = layout.getABITypeAlign(ty).value() * 8;
    auto* file = debug_file(site->second.first);
    const auto line = site->second.second;
    const auto display_name = name.rfind("$Private$", 0) == 0
        ? name.substr(name.rfind('$') + 1) : name;
    auto* forward = debug_info_->createReplaceableCompositeType(llvm::dwarf::DW_TAG_structure_type,
        display_name, file, file, line, 0, bits, alignment);
    std::vector<llvm::Metadata*> members;
    for (unsigned i = 0; i < shape->getNumElements(); ++i) {
        auto* field = shape->getElementType(i);
        members.push_back(debug_info_->createMemberType(forward, found->second->fields[i].name,
            file, line, layout.getTypeAllocSizeInBits(field).getFixedValue(),
            layout.getABITypeAlign(field).value() * 8, offsets->getElementOffsetInBits(i),
            llvm::DINode::FlagZero, member_types[i]));
    }
    auto* result = debug_info_->createStructType(file, display_name, file, line, bits, alignment,
        llvm::DINode::FlagZero, nullptr, debug_info_->getOrCreateArray(members));
    debug_info_->replaceTemporary(llvm::TempMDNode(forward), result);
    debug_record_types_.emplace(name, result);
    return result;
}

void CodeGenerator::debug_variable(const std::string& name, const std::string& type_name,
                                   llvm::Value* storage, unsigned parameter) {
    auto* slot = llvm::dyn_cast<llvm::AllocaInst>(storage);
    auto* block = builder->GetInsertBlock();
    if (!slot || !block || !debug_scope_ || block->getTerminatorOrNull()) return;
    auto* ty = slot->getAllocatedType();
    auto* debug_type = debug_scalar_type(type_name, ty);
    if (!debug_type) debug_type = debug_record_type(type_name, ty);
    if (!debug_type) return;
    auto* file = debug_file(debug_source_);
    auto* location = builder->getCurrentDebugLocation().get();
    if (parameter) {
        auto* subprogram = debug_scope_->getSubprogram();
        location = llvm::DILocation::get(*context, subprogram->getLine(), 0, subprogram);
    }
    if (!location) return;
    auto* variable = parameter
        ? debug_info_->createParameterVariable(debug_scope_, name, parameter, file,
                                               location->getLine(), debug_type, true)
        : debug_info_->createAutoVariable(debug_scope_, name, file, location->getLine(),
                                          debug_type, true);
    debug_info_->insertDeclare(slot, variable, debug_info_->createExpression(), location, block);
}

void CodeGenerator::debug_local(const std::string& name) {
    if (!debug_scope_ || debug_scope_depth_ != named_values.size()) return;
    const auto value = named_values.back().find(name);
    const auto type = var_type_names_.back().find(name);
    if (value != named_values.back().end() && type != var_type_names_.back().end())
        debug_variable(name, type->second, value->second);
}
