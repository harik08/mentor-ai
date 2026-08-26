import { useEffect } from 'react';

let lockCount = 0;

export function useScrollLock(lock: boolean) {
  useEffect(() => {
    if (!lock) return;
    lockCount++;
    if (lockCount === 1) {
      document.body.style.overflow = 'hidden';
    }
    return () => {
      lockCount = Math.max(0, lockCount - 1);
      if (lockCount === 0) {
        document.body.style.overflow = '';
      }
    };
  }, [lock]);
}
