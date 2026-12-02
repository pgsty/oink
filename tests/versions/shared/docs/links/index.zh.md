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

`[inline](/docs/install/)` and [outside](/docs/install/).

``one ` [double-tick](/docs/install/) span`` and [after-span](/docs/install/).

Unpaired ` before [after-unpaired](/docs/install/).

An escaped \` before [after-escape](/docs/install/) and `[after-escape-code](/docs/install/)`.

`First line
[multiline](/docs/install/)` and [after-multiline](/docs/install/).

````md
```
[fenced](/docs/install/)
````

~~~
[tilde](/docs/install/)
~~~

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

{{< badge text="BadgeBlog" link="/blog/" >}}

{{< badge text="BadgeLatest" link="/v4.2/docs/install/" >}}

{{< cards >}}
{{< card title="CardInstall" link="/docs/install/" />}}
{{< card title="CardLatest" link="/v4.2/docs/install/" />}}
{{< /cards >}}

{{< download "manual" >}}
