import React, { useState, useCallback } from 'react';

export interface CodeBlockProps {
  language?: string;
  value?: string;
  children?: React.ReactNode;
}

function extractRawText(node: React.ReactNode): string {
  if (!node) return '';
  if (typeof node === 'string') return node;
  if (typeof node === 'number') return String(node);
  if (Array.isArray(node)) return node.map(extractRawText).join('');
  if (React.isValidElement(node)) {
    const props = node.props as { children?: React.ReactNode };
    return extractRawText(props.children);
  }
  return '';
}

export const CodeBlock: React.FC<CodeBlockProps> = ({ language = 'text', value, children }) => {
  const [copied, setCopied] = useState(false);

  const rawCode = (value !== undefined ? value : extractRawText(children)).replace(/\n$/, '');

  const handleCopy = useCallback(async () => {
    try {
      if (navigator.clipboard && typeof navigator.clipboard.writeText === 'function') {
        await navigator.clipboard.writeText(rawCode);
      } else if (typeof document !== 'undefined' && typeof document.execCommand === 'function') {
        const textarea = document.createElement('textarea');
        textarea.value = rawCode;
        textarea.style.position = 'fixed';
        textarea.style.opacity = '0';
        document.body.appendChild(textarea);
        textarea.focus();
        textarea.select();
        document.execCommand('copy');
        document.body.removeChild(textarea);
      }
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch (err) {
      console.error('Failed to copy code block:', err);
    }
  }, [rawCode]);

  const displayLang = language.replace(/^language-/, '') || 'code';

  return (
    <div className="code-block-container" role="region" aria-label={`${displayLang} code snippet`}>
      <div className="code-block-header">
        <span className="code-block-lang">{displayLang}</span>
        <button
          className={`code-block-copy-btn ${copied ? 'is-copied' : ''}`}
          onClick={handleCopy}
          aria-label={copied ? 'Copied code to clipboard' : 'Copy code to clipboard'}
          title={copied ? 'Copied!' : 'Copy code'}
        >
          {copied ? (
            <>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.5" className="code-copy-check">
                <polyline points="20 6 9 17 4 12" />
              </svg>
              <span>Copied!</span>
            </>
          ) : (
            <>
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
                <rect x="9" y="9" width="13" height="13" rx="2" ry="2" />
                <path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1" />
              </svg>
              <span>Copy code</span>
            </>
          )}
        </button>
      </div>
      <pre className="code-block-pre">
        <code className={`hljs language-${displayLang}`}>{children !== undefined ? children : value}</code>
      </pre>
    </div>
  );
};
