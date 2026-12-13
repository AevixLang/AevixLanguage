#include "../json_model_schema.hpp"

#include <iostream>

int main() {
    using namespace aevix;
    const std::string source =
        "// model input\n"
        "pub struct Line { amount: i64, valid: bool }\n"
        "pub\n"
        "struct Batch { lines: Line[], external: other.Type }\n";
    const std::string expected =
        "{\"schema\":1,\"records\":[{\"name\":\"Line\",\"line\":2,\"byte_column\":5,"
        "\"fields\":[{\"name\":\"amount\",\"type\":\"i64\"},{\"name\":\"valid\",\"type\":\"bool\"}]},"
        "{\"name\":\"Batch\",\"line\":4,\"byte_column\":1,\"fields\":["
        "{\"name\":\"lines\",\"type\":\"Line[]\"},{\"name\":\"external\",\"type\":\"other.Type\"}]}]}\n";
    auto rejected = [](const std::string& input, std::string_view diagnostic) {
        try {
            (void)json_model_schema_from_source(input);
        } catch (const std::exception& e) {
            return std::string_view(e.what()).find(diagnostic) != std::string_view::npos;
        }
        return false;
    };
    try {
        if (json_model_schema_from_source(source) != expected ||
            json_model_schema_from_source(source) != expected)
            return 1;
        const std::string invalid_prefix = "JSON model accepts only public";
        if (!rejected("", "requires at least one") ||
            !rejected("struct Hidden { field: int }", invalid_prefix) ||
            !rejected("pub struct Box<T> { value: T }", invalid_prefix) ||
            !rejected("import \"./model.aev\" as model;", invalid_prefix) ||
            !rejected("pub func f(): int { return 1; }", invalid_prefix) ||
            !rejected("let not_a_model = " + std::string(8192, '!') + "false;", invalid_prefix) ||
            !rejected("pub struct Empty {}", "requires 1–32 fields") ||
            !rejected("pub struct A { field: int } pub struct A { other: bool }", "duplicate JSON model record") ||
            !rejected("pub struct A { field: int, field: bool }", "duplicate JSON model field") ||
            !rejected("pub struct A { field: " + std::string(129, 'a') + " }", "unsupported JSON model type spelling") ||
            !rejected(source + '\0', "contains a NUL byte") ||
            !rejected(std::string(JSON_MODEL_SOURCE_LIMIT + 1, ' '), "exceeds 256 KiB"))
            return 2;

        std::string at_limit;
        for (std::size_t n = 0; n < JSON_MODEL_ITEM_LIMIT; ++n) {
            at_limit += "pub struct Record_" + std::to_string(n) + " {";
            for (std::size_t i = 0; i < JSON_MODEL_ITEM_LIMIT; ++i) {
                at_limit += "f_" + std::string(27, 'd') + std::to_string(i) + ": " + std::string(128, 't') + ",";
            }
            at_limit += "}\n";
        }
        const auto largest = json_model_schema_from_source(at_limit);
        if (largest.size() >= JSON_MODEL_SOURCE_LIMIT ||
            !rejected(at_limit + "pub struct Extra { field: int }", "too many record declarations"))
            return 3;
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 4;
    }
    return 0;
}
