import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import clsx from "clsx";

const COMPONENTS: Components = {
  p: ({ children }) => (
    <p className="my-2 first:mt-0 last:mb-0 leading-[1.62]">{children}</p>
  ),
  ol: ({ children }) => (
    <ol className="my-2 pl-6 list-decimal space-y-1 marker:text-brown marker:font-mono marker:text-[12.5px]">
      {children}
    </ol>
  ),
  ul: ({ children }) => (
    <ul className="my-2 pl-6 list-disc space-y-1 marker:text-brown">
      {children}
    </ul>
  ),
  li: ({ children }) => (
    <li className="leading-[1.55]">{children}</li>
  ),
  strong: ({ children }) => (
    <strong className="font-semibold text-ink">{children}</strong>
  ),
  em: ({ children }) => (
    <em className="italic text-ink-soft">{children}</em>
  ),
  code: ({ children, className }) => {
    const isBlock = /language-/.test(className ?? "");
    if (isBlock) {
      return (
        <pre className="my-3 px-3 py-2 border border-ink/15 bg-ink/[0.04] font-mono text-[12.5px] leading-[1.5] text-ink whitespace-pre-wrap overflow-x-auto">
          <code>{children}</code>
        </pre>
      );
    }
    return (
      <code className="font-mono text-[13px] bg-ink/[0.05] px-[3px] py-[1px] border border-ink/10 text-ink">
        {children}
      </code>
    );
  },
  h1: ({ children }) => <h3 className="font-sans font-semibold text-[17px] mt-3 mb-2 text-ink">{children}</h3>,
  h2: ({ children }) => <h4 className="font-sans font-semibold text-[16px] mt-3 mb-2 text-ink">{children}</h4>,
  h3: ({ children }) => <h5 className="font-sans font-semibold text-[15px] mt-2 mb-1 text-ink">{children}</h5>,
  hr: () => <hr className="my-4 border-ink/15" />,
  a: ({ href, children }) => (
    <a href={href} target="_blank" rel="noreferrer" className="text-oxblood underline decoration-oxblood/40 underline-offset-2 hover:decoration-oxblood">
      {children}
    </a>
  ),
  blockquote: ({ children }) => (
    <blockquote className="my-3 pl-3 border-l-2 border-ink/25 text-ink-soft italic">
      {children}
    </blockquote>
  ),
  table: ({ children }) => (
    <div className="my-3 overflow-x-auto border border-ink/15">
      <table className="w-full font-mono text-[12.5px]">{children}</table>
    </div>
  ),
  th: ({ children }) => (
    <th className="px-3 py-1.5 text-left text-brown font-medium border-b border-ink/15 bg-ink/[0.03]">{children}</th>
  ),
  td: ({ children }) => (
    <td className="px-3 py-1.5 text-ink border-b border-ink/8 last:border-b-0">{children}</td>
  ),
};

export function Markdown({ children, className }: { children: string; className?: string }) {
  return (
    <div className={clsx("font-sans text-[15.5px] text-ink", className)}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={COMPONENTS}>
        {children}
      </ReactMarkdown>
    </div>
  );
}
