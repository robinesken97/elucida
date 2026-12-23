/** Die Texte der Oberfläche. Python liefert sie in der gewählten Sprache; die
 *  Hülle reicht sie mit `setTexts` herein. Als `$state`, damit jede Vorlage
 *  (und die Zeichnung im Bild) nach einem Wechsel neu schreibt. */
export const texts = $state<Record<string, string>>({});

export function setTexts(next: Record<string, string>): void {
  for (const key of Object.keys(texts)) if (!(key in next)) delete texts[key];
  Object.assign(texts, next);
}

/** Der Text zu `key`, `{name}` durch `args.name` ersetzt. Ein unbekannter
 *  Schlüssel bleibt stehen, damit die Lücke auffällt. */
export function t(key: string, args?: Record<string, string | number>): string {
  const text = texts[key] ?? key;
  if (!args) return text;
  return text.replace(/\{(\w+)\}/g, (match, name: string) =>
    name in args ? String(args[name]) : match,
  );
}
