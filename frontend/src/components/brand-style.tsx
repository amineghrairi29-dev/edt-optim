import { type Charter, charterCss } from "@/lib/branding";

/**
 * An establishment's charter, in the HTML the server sends: the first paint already has its
 * colours and fonts, JavaScript or not. The CSS holds only checked hex codes and stacks of
 * the catalogue (lib/branding.ts).
 */
export function BrandStyle({ charter }: { charter: Charter | null }) {
  const css = charter ? charterCss(charter) : "";
  if (!css) return null;
  return <style data-charter="" dangerouslySetInnerHTML={{ __html: css }} />;
}
