# Bounded XML 1.0 (development)

**English** · [Русский](ru/stdlib-xml.ru.md)

`std:xml` reads an in-memory UTF-8 XML 1.0 document and writes escaped
text and simple markup. It has no filesystem or network access. The
parser rejects all DTDs and declarations other than the optional
initial XML 1.0 declaration; named references are only the five
predefined XML entities. Numeric references are allowed only for XML
1.0 characters. External entities, entity declarations, XML 1.1 and
non-UTF-8 encodings are unsupported. The optional UTF-8 BOM is consumed.

## Reading

Create `reader(source)`, then call `read_event(ref cursor)` until
`EventKind.DocumentEnd`. A successful event has `kind`, `name`, `text`
and a zero-based source byte `position`. Attributes follow a `Start`,
and `<empty/>` yields `Start` and `End`. Events expose text, attributes,
comments and processing instructions; CDATA yields `Text`.
Whitespace around the single root is omitted. Line endings and
attribute whitespace are normalized according to XML 1.0 without a DTD.
Names preserve their original spelling; prefixes and xmlns attributes
are lexically read, not resolved to namespace URIs.

**Read until DocumentEnd before treating the whole document as valid.**
The cursor can emit a start or prior attribute before finding an error
downstream. Errors are sticky and carry a code and source byte offset.
Keep the cursor and input in a live arena. Returned event strings can
be consumed in a shorter arena; the internal stacks store offsets.
Use the constructor, do not edit the reader's implementation fields.

Per document: 1 MiB of input bytes, depth at most 64, at most 64
attributes per element, names at most 256 bytes. Bounded XML is not a
DOM, query processor, schema validator or chunked network reader.

## Writing

- `escape_text` and `escape_attribute` validate UTF-8 and permitted
  XML characters; the latter also escapes both quotes and writes
  normalization-sensitive whitespace as character references.
- `text_element(name, content)` writes escaped text between balanced
  tags. `start_element`, `end_element`, and `empty_element` emit simple
  tag fragments. `write_attribute` emits one leading-space attribute
  fragment; it is intended for use inside a caller's opening tag.
- Each result is bounded to 1 MiB. Fragments are not a document
  builder: the caller remains responsible for combining only valid
  names, avoiding duplicate attributes, and balancing tags.

Reference: [W3C XML 1.0, Fifth Edition](https://www.w3.org/TR/REC-xml/).
