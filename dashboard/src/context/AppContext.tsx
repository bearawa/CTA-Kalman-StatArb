import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import { api } from '../api/client';

type AppContextValue = {
  timeframe: string;
  setTimeframe: (tf: string) => void;
  timeframes: string[];
  selectedPair: string | null;
  setSelectedPair: (pair: string | null) => void;
};

const AppContext = createContext<AppContextValue | null>(null);

export function AppProvider({ children }: { children: ReactNode }) {
  const [timeframes, setTimeframes] = useState<string[]>(['H1']);
  const [timeframe, setTimeframe] = useState('H1');
  const [selectedPair, setSelectedPair] = useState<string | null>(null);

  useEffect(() => {
    api
      .timeframes()
      .then((r) => {
        if (r.timeframes.length) {
          setTimeframes(r.timeframes);
          if (!r.timeframes.includes(timeframe)) {
            setTimeframe(r.timeframes.includes('H1') ? 'H1' : r.timeframes[0]);
          }
        }
      })
      .catch(() => undefined);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const onSetTf = useCallback((tf: string) => setTimeframe(tf), []);

  const value = useMemo(
    () => ({
      timeframe,
      setTimeframe: onSetTf,
      timeframes,
      selectedPair,
      setSelectedPair,
    }),
    [timeframe, onSetTf, timeframes, selectedPair],
  );

  return <AppContext.Provider value={value}>{children}</AppContext.Provider>;
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useApp must be used within AppProvider');
  return ctx;
}
