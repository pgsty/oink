---
title: Links ZH
translation_notice: en
---

[local](/docs/install/)
[anchor](/docs/install/?tab=hba#hba)
[relative](install.md)
[self](#hba)
[english](/en/docs/install/)
[chinese](/zh/docs/install/)
[other](/v3.2/docs/install/)
[both](/v3.2/en/docs/install/)
[reversed](/en/v3.2/docs/install/)
[home](/)
[static](/favicon.svg)
[relative-file](files/report%20one.txt)
[external](https://example.net/)
[fallback](/blog/)
[bundle](notes.txt)
[global](/sample.txt)
[missing](/nowhere/)
[explicit-miss](/v3.2/docs/vault/)
[titled](/docs/install/ "install guide")
[alias](/docs/setup/)
[alias-version](/v3.2/docs/setup/)
[alias-latest](/docs/safe/)
[alias-over-latest](/docs/next/)
[print](/_print/docs/)
[url-relative](../install/)
[markdown-output](/docs/install/index.md)
[markdown-english](/en/docs/install/index.md)
[markdown-version](/v3.2/docs/install/index.md)
[parent-source](../vault.md)

`[inline](/docs/install/)` and [outside](/docs/install/).

``one ` [double-tick](/docs/install/) span`` and [after-span](/docs/install/).

Unpaired ` before [after-unpaired](/docs/install/).

An escaped \` before [after-escape](/docs/install/) and `[after-escape-code](/docs/install/)`.

`First line
[multiline](/docs/install/)` and [after-multiline](/docs/install/).

[tick-title](/docs/install/ "Use `apt` with [title-literal](/docs/install/)").

[读 `] [label-code](/docs/install/)`](
  </docs/install/>
  'Use `apt`').

A <span title="` [attr-literal](/docs/install/) >">tag</span> [between-tags](/docs/install/) <span title="`">two</span>.

> 引用 <span
> title="`">one</span> [between-quoted-tags](/docs/install/) <span title="`">two</span>.

An escaped \``[short-run-code](/docs/install/)` and [after-short-run](/docs/install/).

An even \\``[even-run-code](/docs/install/)`` and [after-even-run](/docs/install/).

Code starts first: `[before-tag](/docs/install/) <em title="` [after-early-close](/docs/install/)">.

![`[alt-code](/docs/install/)` and [alt-link](/docs/install/ "Use `apt`")](/docs/install/ "Use `apt`") and [after-image-title](/docs/install/).

````md
```
[fenced](/docs/install/)
````

~~~
[tilde](/docs/install/)
~~~

- ```text
  [item-fence](/docs/install/)
  ```

[after-item-fence](/docs/install/)

- parent
    - [nested-four](/docs/install/)

1. step

    [item-paragraph](/docs/install/)

        [list-code](/docs/install/)

Paragraph.

    [indented-code](/docs/install/)

> [quoted](/docs/install/)
>
>     [quote-code](/docs/install/)

Term
:   [definition](/docs/install/)

    [definition-paragraph](/docs/install/)

- - -

    [rule-code](/docs/install/)

`span
[span-reference]: /docs/install/
end` and [after-span-reference](/docs/install/).

Body.

    ~~~

[after-indented-fence](/docs/install/)

Body.

    indented
[after-indented-line](/docs/install/)

-  item

 	  [tab-paragraph](/docs/install/)

![pictured][picture] and [quoted-reference][quote-ref].

[picture]: /docs/install/

> [quote-ref]: /docs/install/

[reference][install-ref] and a note[^note].

[install-ref]: /docs/install/ "Install"
[^note]: /docs/install/

[archive-reference][two-lines] and [quoted-next][quoted-lines].

[two-lines]:
  </docs/install/?tab=hba#hba>
  "Install archive"

> [quoted-lines]:
>   /docs/install/

[heading-reference][after-heading] and [list-reference][after-item].

## Reference definitions
[after-heading]: /docs/install/

- First item
- [after-item]: /docs/install/

A paragraph continues here
[literal-definition]: /docs/install/

\[escaped-label](/docs/install/) and unmatched](/docs/install/).
[`install`](/docs/install/) and [caption](/docs/install/
  "Installation").

{{< badge text="BadgeBlog" link="/blog/" >}}

{{< badge text="BadgeLatest" link="/v4.2/docs/install/" >}}

{{< cards >}}
{{< card title="CardInstall" link="/docs/install/" />}}
{{< card title="CardLatest" link="/v4.2/docs/install/" />}}
{{< /cards >}}

{{< download "manual" >}}

~~~text
- ~~~
[outer-fence-example](/docs/install/)
~~~

- ~~~md
  [unterminated-example](/docs/install/)

[after-list-end](/docs/install/)

- List item
  ~~~
  [continued-fence](/docs/install/)

[after-continued-fence](/docs/install/)

[text-reference][shared-ref] and [after-inline-example][span-ref].

[shared-ref]: /docs/install/
[span-ref]: /docs/install/

```markdown
![example][shared-ref]
```

`![example][span-ref]`

[rule-reference][after-rule] and [comment-reference][after-comment].

***
[after-rule]: /docs/install/

<!-- note -->
[after-comment]: /docs/install/

[outer [inner](/docs/install/)](/docs/install/)
[outer [from-ref][shared-ref]](/docs/install/)
[outer ![`picture`][picture]](/docs/install/)

[escaped-punctuation](\/en\/docs\/english\-only\/) and [escaped-reference][escaped-path].

[escaped-path]: <\/docs\/install\/>

- Last item before a top-level fence
```text
fence at column zero
```

    [after-top-fence-code](/docs/install/)

- Quoted example

  >     [quoted-item-code](/docs/install/)

  [after-quoted-code](/docs/install/)

- > ```text
  > [item-quote-fence](/docs/install/)
  > ```

  [after-item-quote](/docs/install/)

-	Item with a tab

    [tab-item-prose](/docs/install/)

 > -	Quoted item with a tab
 >
 >     [quoted-tab-prose](/docs/install/)
 >
 >         [quoted-tab-code](/docs/install/)

> [quoted-multiline](
>   /docs/install/) and [quoted-title](/docs/install/
>   "Quoted").

[paren-escaped](/docs/install/ (a \) b))

[setext-def]: /docs/install/
===
[after-equals]: /docs/install/

[setext-dash]:
  /docs/install/
  "Two dashes"
--
[after-dashes]: /docs/install/

[use-setext][setext-def], [use-dash][setext-dash], [after-equals] and [after-dashes].

[before-heading]: /docs/install/
Setext Heading
===
[after-setext-heading]: /docs/install/

[use-before-heading][before-heading] and [use-after-setext][after-setext-heading].
