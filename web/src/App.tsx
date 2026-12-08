/* ForgeBench — App shell: state-driven view switching (no router lib),
   rail + topbar + main panel + log drawer + modals + toasts. */
import { useForge } from './forge'
import { LogDrawer, Modals, Rail, Toasts, TopBar } from './components'
import { StartScreen } from './StartScreen'
import { MonitorScreen } from './MonitorScreen'
import { CompareScreen } from './CompareScreen'
import { ResultCardScreen } from './ResultCardScreen'
import { HistoryScreen } from './HistoryScreen'

export default function App() {
  const f = useForge()

  const main = (() => {
    switch (f.view) {
      case 'start': return <StartScreen f={f} />
      case 'bench':
      case 'finetune':
      case 'verify': return <MonitorScreen f={f} />
      case 'compare': return <CompareScreen f={f} />
      case 'card': return <ResultCardScreen f={f} />
      case 'history': return <HistoryScreen f={f} />
      default: return <StartScreen f={f} />
    }
  })()

  const showRail = f.view !== 'start' || f.runId != null

  return (
    <div className="app">
      <TopBar f={f} />
      <div className="shell">
        {showRail && <Rail f={f} />}
        <main className="main" style={showRail ? undefined : { maxWidth: 900, margin: '0 auto', width: '100%' }}>
          {main}
        </main>
      </div>
      <LogDrawer f={f} />
      <Modals f={f} />
      <Toasts f={f} />
    </div>
  )
}