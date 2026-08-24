import React from 'react';

// Simple, robust inline-code / block-code Markdown parsing

export const renderInline = (text: string): React.ReactNode[] => {
  const inlineRegex = /(\*\*\*.*?\*\*\*|\*\*.*?\*\*|\*.*?\*|`.*?`)/g;
  const parts = text.split(inlineRegex);
  return parts.map((part, idx) => {
    if (part.startsWith('***') && part.endsWith('***')) {
      return <strong key={idx}><em>{part.slice(3, -3)}</em></strong>;
    }
    if (part.startsWith('**') && part.endsWith('**')) {
      return <strong key={idx}>{part.slice(2, -2)}</strong>;
    }
    if (part.startsWith('*') && part.endsWith('*')) {
      return <em key={idx}>{part.slice(1, -1)}</em>;
    }
    if (part.startsWith('`') && part.endsWith('`')) {
      return <code key={idx} className="inline-code">{part.slice(1, -1)}</code>;
    }
    return part;
  });
};

export const parseMarkdown = (text: string): React.ReactNode[] | null => {
  if (!text) return null;
  const parts = text.split(/(```[\s\S]*?```)/g);
  
  return parts.map((part, index) => {
    // Code Blocks
    if (part.startsWith('```') && part.endsWith('```')) {
      const codeLines = part.slice(3, -3).trim().split('\n');
      let lang = 'code';
      let code = codeLines.join('\n');
      
      if (codeLines[0] && !codeLines[0].includes(' ') && codeLines[0].length < 15) {
        lang = codeLines[0];
        code = codeLines.slice(1).join('\n');
      }
      return (
        <pre key={index} className="code-block">
          <div className="code-header">{lang}</div>
          <code>{code}</code>
        </pre>
      );
    }

    // Paragraphs & Inline parsing
    const lines = part.split('\n');
    return (
      <div key={index} className="text-paragraph">
        {lines.map((line, lIdx) => {
          if (line.trim().startsWith('- ')) {
            return <li key={lIdx}>{renderInline(line.trim().substring(2))}</li>;
          }
          if (line.trim().startsWith('* ')) {
            return <li key={lIdx}>{renderInline(line.trim().substring(2))}</li>;
          }
          if (!line.trim()) return <div key={lIdx} className="paragraph-spacer" />;
          return <p key={lIdx}>{renderInline(line)}</p>;
        })}
      </div>
    );
  });
};
