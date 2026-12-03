---
title: Markdown owner
---

![inline](image.md) and ![reference][picture] and ![shared][shared].
![an [inline link](image-label.md)](image.md) and ![a [reference][unused]][picture].

[picture]: picture.md
[shared]: shared.md
[full]:
  <reference.md>
[collapsed]: collapsed.md
[shortcut]: shortcut.md
[unused]: unused.md
[first]: #here
[first]: shadowed.md

[valid][first] and \[literal](escaped.md).
An inline <span title="[literal](attribute.md)">tag</span> and <!-- [literal](comment.md) -->.

`[code](inline-code.md) and [shortcut]`

\``[short-run](escaped-run-code.md)` and ``[backslash](span-end.md)\``.

A <span title="` [literal](tick-attribute.md)">tag</span> and ![`image`](tick-image.md "Use `apt`").

> An inline <span
> title="` [literal](quoted-attribute.md)">tag</span>.

```markdown
[code](fenced-code.md)
[full]
```

    [code](indented-code.md)

<div>
[literal](raw-html.md)
</div>

<pre>

[literal](pre.md)
</pre>

[setext-quiet]: #here
===
[after-setext-unused]: never-a-def.md

Literal [after-setext-unused].

{{< probe >}}
