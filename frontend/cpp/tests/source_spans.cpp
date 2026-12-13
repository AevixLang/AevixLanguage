#include "../lexer.hpp"
#include <iostream>
#include <string_view>

int main() {
    using namespace aevix;
    const std::string source = " \t// привет\r\n"
        "let x = \"A\\n//\\\"B\"; /* keep\n spaces */\n"
        "let y = f\"{x}\"; // last";
    auto bytes = [&](SourceSpan s) -> std::string_view {
        if (s.begin > s.end || s.end > source.size()) {
            throw std::runtime_error("invalid byte range");
        }
        return std::string_view(source).substr(s.begin, s.end - s.begin);
    };

    std::vector<CommentSpan> comments;
    auto tokens = Lexer(source).tokenize(&comments);
    const auto normal = Lexer(source).tokenize();
    if (comments.size() != 3 || comments[0].kind != CommentKind::Line ||
        bytes(comments[0].span) != "// привет" || comments[1].kind != CommentKind::Block ||
        bytes(comments[1].span) != "/* keep\n spaces */" ||
        bytes(comments[2].span) != "// last") {
        std::cerr << "comment boundaries corrupted\n";
        return 1;
    }
    const std::vector<std::string_view> expected = {
        "let", "x", "=", "\"A\\n//\\\"B\"", ";", "let", "y", "=", "f\"{x}\"", ";", "",
    };
    if (tokens.size() != expected.size() || tokens.size() != normal.size()) return 2;
    for (std::size_t i = 0; i < tokens.size(); ++i) {
        const auto& t = tokens[i];
        if (bytes(t.span) != expected[i] || t.type != normal[i].type ||
            t.value != normal[i].value || t.line != normal[i].line || t.col != normal[i].col) {
            std::cerr << "raw source or parser token changed: " << i << '\n';
            return 3;
        }
    }
    if (tokens[3].value != "A\n//\"B" || tokens[8].type != TokType::FSTRING ||
        tokens.back().span.begin != source.size() || tokens.back().span.end != source.size()) return 4;
    try {
        Lexer(" /* invalid").tokenize(&comments);
        return 5;
    } catch (const SourceError& e) {
        if (e.line != 1 || e.col != 2) return 6;
    }
    return 0;
}
