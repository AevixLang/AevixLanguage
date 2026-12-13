#pragma once

#include "parser.hpp"

#include <algorithm>
#include <filesystem>
#include <fstream>
#include <locale>
#include <set>
#include <sstream>
#include <stdexcept>
#include <string_view>

namespace aevix {

inline constexpr int JSON_MODEL_SCHEMA_VERSION = 1;
inline constexpr std::size_t JSON_MODEL_SOURCE_LIMIT = 256 * 1024;
inline constexpr std::size_t JSON_MODEL_ITEM_LIMIT = 32;
inline constexpr std::size_t JSON_MODEL_TYPE_LIMIT = 128;

inline std::string json_model_schema_from_source(const std::string& source) {
    if (source.size() > JSON_MODEL_SOURCE_LIMIT)
        throw std::runtime_error("JSON model source exceeds 256 KiB");
    if (source.find('\0') != std::string::npos)
        throw std::runtime_error("JSON model source contains a NUL byte");

    // The declaration flags are still present before imports and generic
    // materialization; they are not part of the ordinary AST wire schema.
    const auto model = Parser(Lexer(source).tokenize()).parse_public_record_model(JSON_MODEL_ITEM_LIMIT);
    if (model.body.empty()) throw std::runtime_error("JSON model requires at least one record declaration");

    std::ostringstream wire;
    wire.imbue(std::locale::classic());
    wire << "{\"schema\":" << JSON_MODEL_SCHEMA_VERSION << ",\"records\":[";
    std::set<std::string> records;
    auto safe = [](const std::string& token, std::size_t limit, std::string_view extra = {}) {
        // Emit only ASCII grammar tokens without JSON escape characters. If
        // the frontend ever admits a new spelling, this protocol stays bounded.
        return !token.empty() && token.size() <= limit &&
            std::all_of(token.begin(), token.end(), [&](char c) {
                return (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
                    (c >= '0' && c <= '9') || c == '_' || extra.find(c) != std::string_view::npos;
            });
    };
    for (const auto& stmt : model.body) {
        const auto* record = std::get_if<StructDecl>(&stmt->node);
        auto reject = [&](const std::string& message) {
            throw SourceError(message, stmt->line, stmt->col);
        };
        if (!stmt->public_declaration || !record || !record->type_parameters.empty())
            reject("JSON model accepts only public, non-generic struct declarations");
        if (!safe(record->name, JSON_MODEL_ITEM_LIMIT))
            reject("JSON model record name exceeds 32 ASCII identifier bytes");
        if (!records.empty()) wire << ',';
        if (!records.insert(record->name).second)
            reject("duplicate JSON model record '" + record->name + "'");
        if (record->fields.empty() || record->fields.size() > JSON_MODEL_ITEM_LIMIT)
            reject("JSON model record '" + record->name + "' requires 1–32 fields");
        wire << "{\"name\":\"" << record->name << "\",\"line\":" << stmt->line
             << ",\"byte_column\":" << stmt->col << ",\"fields\":[";
        std::set<std::string> fields;
        for (const auto& field : record->fields) {
            if (!safe(field.name, JSON_MODEL_ITEM_LIMIT))
                reject("JSON model field name exceeds 32 ASCII identifier bytes");
            if (!safe(field.var_type, JSON_MODEL_TYPE_LIMIT, ".<>,[]"))
                reject("unsupported JSON model type spelling for '" + record->name + "." + field.name + "'");
            if (!fields.empty()) wire << ',';
            if (!fields.insert(field.name).second)
                reject("duplicate JSON model field '" + record->name + "." + field.name + "'");
            wire << "{\"name\":\"" << field.name << "\",\"type\":\"" << field.var_type << "\"}";
        }
        wire << "]}";
    }
    wire << "]}\n";
    return wire.str();
}

inline std::string json_model_schema_from_file(const std::filesystem::path& path) {
    if (!std::filesystem::is_regular_file(path))
        throw std::runtime_error("JSON model must be a regular file");
    std::ifstream input(path, std::ios::binary);
    if (!input) throw std::runtime_error("cannot open JSON model source");
    std::string source(JSON_MODEL_SOURCE_LIMIT + 1, '\0');
    input.read(source.data(), static_cast<std::streamsize>(source.size()));
    const auto size = static_cast<std::size_t>(input.gcount());
    if (input.bad()) throw std::runtime_error("cannot read JSON model source");
    if (size > JSON_MODEL_SOURCE_LIMIT)
        throw std::runtime_error("JSON model source exceeds 256 KiB");
    source.resize(size);
    return json_model_schema_from_source(source);
}

} // namespace aevix
