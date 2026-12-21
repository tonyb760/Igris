import { Navigate, Route, Routes } from 'react-router';
import { IgrisPage } from './pages/IgrisPage';

/**
 * Igris has one screen: the Aurora HUD at /igris.
 * Every other path redirects there so the old upstream dashboard never appears.
 */
export default function App() {
  return (
    <Routes>
      <Route path="igris" element={<IgrisPage />} />
      <Route path="*" element={<Navigate to="/igris" replace />} />
    </Routes>
  );
}
