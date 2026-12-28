import 'material-icons/iconfont/filled.css';
import {createRoot} from 'react-dom/client';
import {App} from './App.tsx';
import {Canvas} from './canvas.ts';
import './styles.css';

const canvas = new Canvas();
canvas.start();
createRoot(document.getElementById('app')!).render(<App canvas={canvas} />);
