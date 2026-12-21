import { Fragment, type ReactNode } from "react";

// A deliberately SMALL Markdown renderer for LLM answers: paragraphs, headings,
// "- " and "1. " lists, simple tables, **bold**, *italic*, `code`, and [n] citations.
//
// WHY not a library (react-markdown): one less dependency, and we only need the few
// things our prompt asks the model to use. If answers need more, swap this out.
// SECURITY: everything becomes React elements (never innerHTML), so text from the
// model or from a PDF can't inject HTML or scripts.

type Props = {
  text: string;
  sourceCount: number;
  onCite: (n: number) => void;
};

export function Markdown({ text, sourceCount, onCite }: Props) {
  const inline = (line: string) => renderInline(line, sourceCount, onCite);
  const blocks: ReactNode[] = [];
  const lines = text.replace(/\r\n/g, "\n").split("\n");

  let i = 0;
  while (i < lines.length) {
    const line = lines[i].trim();

    if (!line) {
      i++;
      continue;
    }

    // Headings: "# Title" ... "#### Title" → a bold line (answers are short; no big headings).
    const heading = line.match(/^#{1,6}\s+(.*)$/);
    if (heading) {
      blocks.push(
        <p key={i} className="font-semibold">
          {inline(heading[1])}
        </p>,
      );
      i++;
      continue;
    }

    // Lists: consecutive "- item" / "* item" (bullets) or "1. item" (numbered).
    const listKind = /^[-*•]\s+/.test(line) ? "ul" : /^\d+[.)]\s+/.test(line) ? "ol" : null;
    if (listKind) {
      const items: string[] = [];
      const marker = listKind === "ul" ? /^[-*•]\s+/ : /^\d+[.)]\s+/;
      while (i < lines.length && marker.test(lines[i].trim())) {
        items.push(lines[i].trim().replace(marker, ""));
        i++;
      }
      const List = listKind;
      blocks.push(
        <List
          key={i}
          className={`space-y-1 pl-5 ${listKind === "ul" ? "list-disc" : "list-decimal"}`}
        >
          {items.map((item, n) => (
            <li key={n}>{inline(item)}</li>
          ))}
        </List>,
      );
      continue;
    }

    // Tables: consecutive lines starting with "|". The "|---|---|" row is skipped.
    if (line.startsWith("|")) {
      const rows: string[][] = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        const row = lines[i].trim();
        if (!/^\|[\s:|-]+\|?$/.test(row)) {
          rows.push(row.replace(/^\||\|$/g, "").split("|").map((cell) => cell.trim()));
        }
        i++;
      }
      const [head, ...body] = rows;
      blocks.push(
        <div key={i} className="overflow-x-auto">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr>
                {head?.map((cell, n) => (
                  <th key={n} className="border border-stone-200 bg-stone-50 px-2 py-1.5 font-semibold">
                    {inline(cell)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {body.map((row, r) => (
                <tr key={r}>
                  {row.map((cell, n) => (
                    <td key={n} className="border border-stone-200 px-2 py-1.5 align-top">
                      {inline(cell)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>,
      );
      continue;
    }

    // Paragraph: consecutive plain lines, kept as separate lines.
    const paragraph: string[] = [];
    while (i < lines.length && lines[i].trim() && !isBlockStart(lines[i].trim())) {
      paragraph.push(lines[i].trim());
      i++;
    }
    blocks.push(
      <p key={i}>
        {paragraph.map((text, n) => (
          <Fragment key={n}>
            {n > 0 && <br />}
            {inline(text)}
          </Fragment>
        ))}
      </p>,
    );
  }

  return <div className="space-y-3 text-sm leading-relaxed">{blocks}</div>;
}

function isBlockStart(line: string): boolean {
  return /^(#{1,6}\s|[-*•]\s|\d+[.)]\s|\|)/.test(line);
}

// Inline pieces, in priority order: **bold**, `code`, [n] citation, *italic*.
const INLINE = /(\*\*[^*]+\*\*|`[^`]+`|\[\d+\]|\*[^*\s][^*]*\*)/g;

function renderInline(text: string, sourceCount: number, onCite: (n: number) => void): ReactNode[] {
  return text.split(INLINE).map((part, n) => {
    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return (
        <strong key={n} className="font-semibold">
          {part.slice(2, -2)}
        </strong>
      );
    }
    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <code key={n} className="rounded bg-stone-100 px-1 font-mono text-[0.85em]">
          {part.slice(1, -1)}
        </code>
      );
    }
    const citation = part.match(/^\[(\d+)\]$/);
    if (citation) {
      const number = Number(citation[1]);
      if (number < 1 || number > sourceCount) return null; // points at nothing: hide it
      return <Citation key={n} number={number} onClick={() => onCite(number)} />;
    }
    if (part.startsWith("*") && part.endsWith("*") && part.length > 2) {
      return <em key={n}>{part.slice(1, -1)}</em>;
    }
    // Any stray "**" the model left unbalanced shouldn't show up as asterisks.
    return <Fragment key={n}>{part.replace(/\*\*/g, "")}</Fragment>;
  });
}

function Citation({ number, onClick }: { number: number; onClick: () => void }) {
  return (
    <sup>
      <button
        type="button"
        onClick={onClick}
        title={`Show source ${number}`}
        className="ml-0.5 rounded px-[3px] text-[9px] font-semibold leading-none text-brand-700 ring-1 ring-brand-200 hover:bg-brand-50"
      >
        {number}
      </button>
    </sup>
  );
}
