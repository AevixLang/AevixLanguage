# Verified bounded HTTPS client (development)

**English** · [Русский](ru/stdlib-https.ru.md)

`std:https.request(method, address, body, timeout_ms, body_limit)` performs
a synchronous request and returns `Result<Response, HttpsCode>`. The
`Response` contains an HTTP status and the exact response body bytes.
HTTP error status codes still return a response; transport errors do not.

| `Method` | Request body | Response |
| --- | --- | --- |
| `Get` | Must be empty. | Status and response body. |
| `Head` | Must be empty. | Status and an empty body; `body_limit = 0` is valid. |
| `Post` | Bytes, including NUL, up to 1 MiB. Empty is valid. | Status and response body. |

`request_with_ca_file(method, address, ca_file, body, timeout_ms, body_limit)`
explicitly supplies a non-empty CA file to the native provider. Trust that
file before using it. The provider verifies the certificate chain and the
hostname in both cases and requires TLS 1.2 or newer. The existing `get`
and `get_with_ca_file` remain convenience wrappers with the same arguments
and result.

```aev
import "std:https" as https;

func submit(endpoint: string, payload: string): Result<int, https.HttpsCode> {
    let reply = https.request(https.Method.Post, endpoint, payload, 4000, 65536)?;
    return Result<int, https.HttpsCode>.Ok(reply.status);
}
```

POST uses fixed `Content-Type: application/octet-stream` and an explicit
length; no special upload mode, arbitrary headers, URL credentials, cookies,
or automatic redirects are provided. The client does not use proxies
from the environment, honor fragments, or accept plain HTTP. It is not a
policy for choosing which HTTPS hosts an application should contact. Apply
any application-specific destination allowlist before making requests.

Timeouts are 1–600,000 ms, including name resolution. The configurable
response body limit is 0–1 MiB, and the independent response header limit is
16 KiB, including interim headers. Failure to stay within either cap discards
the partial response body and returns `Limit`. Oversized request input and
body data supplied to GET or HEAD return `InvalidArgument` before I/O.
The returned body lives in the calling arena. A POST timeout does not
prove that the server did not apply the request.

The native adapter loads a compatible system libcurl on first use (macOS or
Linux). It requires a TLS backend and asynchronous DNS. Lack of a compatible
adapter returns `Unavailable` and does not fall back to a shell command or
insecure TLS.
