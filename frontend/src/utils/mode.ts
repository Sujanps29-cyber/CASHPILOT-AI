import { useEffect, useState } from 'react';
import type { AppMode } from '../types';

const MODE_STORAGE_KEY = 'cashpilot-mode';

export function getInitialMode(): AppMode {
  try {
    const saved = localStorage.getItem(MODE_STORAGE_KEY);
    if (saved === 'simple' || saved === 'research') {
      return saved;
    }
  } catch {
    // Ignore storage access errors
  }
  return 'simple';
}

export function useAppMode() {
  const [mode, setMode] = useState<AppMode>(getInitialMode);

  useEffect(() => {
    try {
      localStorage.setItem(MODE_STORAGE_KEY, mode);
    } catch {
      // Ignore storage access errors
    }
  }, [mode]);

  const toggleMode = () => setMode((prev) => (prev === 'simple' ? 'research' : 'simple'));

  return { mode, setMode, toggleMode };
}
