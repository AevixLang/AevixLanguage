#pragma once

#include "lexer.hpp"
#include "parser.hpp"
#include <algorithm>
#include <string_view>

namespace aevix {

struct FormatLexeme {
    SourceSpan span;
    TokType token;
    bool comment;
    bool line_comment;
    bool type_angle = false;
    bool unary_minus = false;
};

inline std::vector<FormatLexeme> checked_format_lexemes(const std::string& source) {
    std::vector<CommentSpan> comments;
    auto tokens = Lexer(source).tokenize(&comments);
    // Parse the source itself, not its dependencies. An incomplete or
    // invalid document must not be rewritten.
    ParserSourceHints hints;
    Parser(tokens, &hints).parse();
    std::sort(hints.type_angles.begin(), hints.type_angles.end());
    std::sort(hints.unary_minuses.begin(), hints.unary_minuses.end());

    std::vector<FormatLexeme> result;
    result.reserve(tokens.size() - 1 + comments.size());
    std::size_t next_comment = 0;
    for (const auto& token : tokens) {
        while (next_comment < comments.size() && comments[next_comment].span.begin < token.span.begin) {
            const auto& c = comments[next_comment++];
            result.push_back({c.span, TokType::EOF_TOKEN, true, c.kind == CommentKind::Line});
        }
        if (token.type != TokType::EOF_TOKEN) {
            const auto at = token.span.begin;
            result.push_back({token.span, token.type, false, false,
                std::binary_search(hints.type_angles.begin(), hints.type_angles.end(), at),
                std::binary_search(hints.unary_minuses.begin(), hints.unary_minuses.end(), at)});
        }
    }
    return result;
}

inline bool format_binary_operator(TokType t) {
    switch (t) {
        case TokType::PLUS: case TokType::MINUS: case TokType::STAR:
        case TokType::SLASH: case TokType::MOD: case TokType::EQ:
        case TokType::PLUS_EQ: case TokType::MINUS_EQ: case TokType::STAR_EQ:
        case TokType::SLASH_EQ: case TokType::MOD_EQ: case TokType::EQ_EQ:
        case TokType::BANG_EQ: case TokType::LT: case TokType::GT:
        case TokType::LT_EQ: case TokType::GT_EQ:
        case TokType::AMP_AMP: case TokType::PIPE_PIPE: case TokType::ARROW:
            return true;
        default: return false;
    }
}

inline bool format_can_end_expression(TokType t) {
    switch (t) {
        case TokType::NUMBER: case TokType::FLOAT: case TokType::STRING:
        case TokType::BOOL: case TokType::FSTRING: case TokType::IDENT:
        case TokType::RPAREN: case TokType::RBRACKET: case TokType::RBRACE:
        case TokType::QUESTION: case TokType::GT:
            return true;
        default: return false;
    }
}

inline bool format_needs_space(const FormatLexeme& a, const FormatLexeme& b) {
    if (a.comment || b.comment) return true;
    const auto left = a.token;
    const auto right = b.token;
    if (right == TokType::SEMI || right == TokType::COMMA || right == TokType::COLON ||
        right == TokType::RPAREN || right == TokType::RBRACKET || right == TokType::QUESTION ||
        right == TokType::DOT || left == TokType::DOT || left == TokType::LPAREN ||
        left == TokType::LBRACKET || left == TokType::RANGE_EXCLUSIVE ||
        right == TokType::RANGE_EXCLUSIVE) return false;
    if (left == TokType::LBRACE && right == TokType::RBRACE) return false;
    if ((a.type_angle && left == TokType::LT) ||
        (b.type_angle && (right == TokType::LT || right == TokType::GT))) return false;
    if (left == TokType::BANG || a.unary_minus) return false;
    if ((!a.type_angle && format_binary_operator(left)) ||
        (!b.type_angle && format_binary_operator(right))) return true;
    if (right == TokType::LPAREN) {
        return left == TokType::KW_IF || left == TokType::KW_WHILE || left == TokType::KW_FOR ||
            left == TokType::KW_MATCH || left == TokType::KW_RETURN ||
            left == TokType::LBRACE || left == TokType::RBRACE || left == TokType::COMMA ||
            left == TokType::SEMI || left == TokType::COLON;
    }
    if (right == TokType::LBRACKET && format_can_end_expression(left)) return false;
    return true;
}

// The first printer only normalizes whitespace. Raw lexemes (including
// comments and string spelling) do not move, disappear, or get rewritten.
inline std::string format_source(const std::string& source) {
    const auto input = checked_format_lexemes(source);
    if (input.empty()) return "";
    const std::string_view view(source);
    std::string out;
    out.reserve(source.size());
    std::size_t indentation = 0;
    auto text = [](std::string_view s, const FormatLexeme& l) {
        return s.substr(l.span.begin, l.span.end - l.span.begin);
    };
    for (std::size_t i = 0; i < input.size(); ++i) {
        const auto& item = input[i];
        if (!item.comment && (item.token == TokType::RBRACE || item.token == TokType::RBRACKET ||
                              item.token == TokType::RPAREN) && indentation != 0) --indentation;
        if (i != 0) {
            const auto& prev = input[i - 1];
            const auto gap = view.substr(prev.span.end, item.span.begin - prev.span.end);
            const auto breaks = std::count(gap.begin(), gap.end(), '\n');
            if (breaks > 0) {
                out.append(breaks > 1 ? 2 : 1, '\n');
                out.append(indentation * 4, ' ');
            } else if (format_needs_space(prev, item)) {
                out += ' ';
            }
        }
        out += text(view, item);
        if (!item.comment) {
            if (item.token == TokType::LBRACE || item.token == TokType::LBRACKET ||
                item.token == TokType::LPAREN) ++indentation;
        }
    }
    out += '\n';

    // Prove both parser inputs and comment placement equivalent. The
    // parser consumes only the ordered token kinds/values, not their layout.
    const auto output = checked_format_lexemes(out);
    if (input.size() != output.size()) throw std::runtime_error("format changed the token or comment count");
    for (std::size_t i = 0; i < input.size(); ++i) {
        if (input[i].token != output[i].token || input[i].comment != output[i].comment ||
            input[i].line_comment != output[i].line_comment ||
            input[i].type_angle != output[i].type_angle || input[i].unary_minus != output[i].unary_minus ||
            text(view, input[i]) != text(out, output[i])) {
            throw std::runtime_error("format changed a token or comment");
        }
    }
    return out;
}

} // namespace aevix
