#include "../formatter.hpp"
#include <iostream>

int main() {
    using namespace aevix;
    const std::string original =
        "// формат\r\n"
        "func   done( x:int ):int{\n"
        "let   greeting= f\"hello {x} // \\n\";/* shape\n keep me */\n"
        "if(x< 2){\n\treturn  -1;\n}else{\n"
        "return  x + 3;\n}\n}\n";
    const std::string expected =
        "// формат\n"
        "func done(x: int): int {\n"
        "    let greeting = f\"hello {x} // \\n\"; /* shape\n keep me */\n"
        "    if (x < 2) {\n        return -1;\n    } else {\n"
        "        return x + 3;\n    }\n}\n";
    try {
        const auto formatted = format_source(original);
        if (formatted != expected || format_source(formatted) != formatted) {
            std::cerr << "unexpected or non-idempotent output:\n" << formatted;
            return 1;
        }
        if (format_source("func id < T >(value:T):T{return value;}\n"
                          "let n=id < int >(2); print n> 1,n<3;\n") !=
            "func id<T>(value: T): T { return value; }\nlet n = id<int>(2); print n > 1, n < 3;\n") return 5;
        const std::string context_input =
            "func load():Result < Option < int >,err.ContextError < Problem > >{\n"
            "return Result < Option < int >,err.ContextError < Problem > >.Ok(Option<int>.None);\n"
            "}\n";
        const std::string context_expected =
            "func load(): Result<Option<int>, err.ContextError<Problem>> {\n"
            "    return Result<Option<int>, err.ContextError<Problem>>.Ok(Option<int>.None);\n"
            "}\n";
        if (format_source(context_input) != context_expected ||
            format_source(context_expected) != context_expected) return 6;
        if (format_source("\t \n") != "" ||
            format_source("   // only comment") != "// only comment\n") return 2;
        try {
            (void)format_source("let x = ;");
            return 3;
        } catch (const SourceError&) {}
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n';
        return 4;
    }
    return 0;
}
