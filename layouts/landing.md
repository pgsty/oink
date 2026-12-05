{{- .Page.Store.Set "tdOutputFormat" "markdown" -}}
{{- partialCached "landing/document.md" . .Site.BaseURL .Site.Language.Lang .Site.Version.Name .Site.Role.Name .Path -}}
