import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppProvider } from './context/AppContext';
import Layout from './components/Layout';
import DashboardPage from './pages/DashboardPage';
import PairsPage from './pages/PairsPage';
import DiagnosticsPage from './pages/DiagnosticsPage';
import RobustnessPage from './pages/RobustnessPage';
import ConfigPage from './pages/ConfigPage';
import LivePage from './pages/LivePage';

export default function App() {
  return (
    <AppProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<DashboardPage />} />
            <Route path="pairs" element={<PairsPage />} />
            <Route path="diagnostics" element={<DiagnosticsPage />} />
            <Route path="diagnostics/:y/:x" element={<DiagnosticsPage />} />
            <Route path="robustness" element={<RobustnessPage />} />
            <Route path="live" element={<LivePage />} />
            <Route path="config" element={<ConfigPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </AppProvider>
  );
}
