import React from 'react';
import { Composer, type ComposerProps } from './Composer';

/**
 * @deprecated Use `src/components/chat/Composer.tsx` directly.
 * Kept as backward-compatible wrapper.
 */
const ChatInput: React.FC<ComposerProps> = (props) => {
  return <Composer {...props} />;
};

export default React.memo(ChatInput);
