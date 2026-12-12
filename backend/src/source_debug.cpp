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
    // Use the debugger's existing C-family source reader. The line table
    // points at Aevix files and is independent of expression evaluation.
    debug_info_->createCompileUnit(llvm::dwarf::DW_LANG_C, debug_file(current_file),
                                  "Aevix", false, "", 0, "",
                                  llvm::DICompileUnit::LineTablesOnly);
}

llvm::DIFile* CodeGenerator::debug_file(const std::string& source) {
    if (auto existing = debug_files_.find(source); existing != debug_files_.end())
        return existing->second;
    const auto file = std::filesystem::path(source);
    auto* entry = debug_info_->createFile(file.filename().string(), file.parent_path().string());
    debug_files_.emplace(source, entry);
    return entry;
}

void CodeGenerator::debug_function(llvm::Function* function, const std::string& source, unsigned line) {
    builder->SetCurrentDebugLocation(llvm::DebugLoc{});
    auto* file = debug_file(source);
    auto* signature = debug_info_->createSubroutineType(debug_info_->getOrCreateTypeArray({}));
    auto* scope = debug_info_->createFunction(file, function->getName(), function->getName(),
                                             file, line, signature, line, llvm::DINode::FlagZero,
                                             llvm::DISubprogram::SPFlagDefinition);
    function->setSubprogram(scope);
}

void CodeGenerator::debug_statement(const Stmt& statement) {
    const auto* block = builder->GetInsertBlock();
    if (!block || statement.line <= 0) return;
    auto* scope = block->getParent()->getSubprogram();
    if (!scope) return;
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
