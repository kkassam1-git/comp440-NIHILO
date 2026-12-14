import { createRoot } from 'react-dom/client'
import App from './App'
import Presenter from './Presenter'
import './style.css'

const presenter = new URLSearchParams(location.search).has('presenter')
document.title = presenter ? 'NIHILO · presenter' : 'NIHILO'
createRoot(document.getElementById('root')).render(presenter ? <Presenter /> : <App />)
