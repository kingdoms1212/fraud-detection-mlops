import { StrictMode } from 'react';
import { createRoot } from 'react-dom/client';
import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { ThemeSelector } from '../shared/theme';
import { App } from './App';
// 뒤 파일이 앞 파일을 덮어쓰므로 순서를 바꾸지 않는다
import './styles/style.css';
import './styles/theme.css';
import './styles/replay.css';
import './styles/modelEvidence.css';
import './styles/modelErrors.css';
import './styles/ops.css';
import './styles/simulation.css';

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="*" element={<App />} />
      </Routes>
      <ThemeSelector />
    </BrowserRouter>
  </StrictMode>,
);
