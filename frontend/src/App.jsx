import { Route, Routes } from 'react-router'

import Layout from './components/Layout.jsx'
import Dashboard from './pages/Dashboard.jsx'
import NewTicket from './pages/NewTicket.jsx'
import NotFound from './pages/NotFound.jsx'
import TicketDetail from './pages/TicketDetail.jsx'

export default function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route index element={<Dashboard />} />
        <Route path="tickets/new" element={<NewTicket />} />
        <Route path="tickets/:id" element={<TicketDetail />} />
        {/* No page links to this address, but there is no login, so it is not protected. */}
        <Route path="support/tickets/:id" element={<TicketDetail isSupport />} />
        <Route
          path="*"
          element={<NotFound title="Page not found">There is no page at this address.</NotFound>}
        />
      </Route>
    </Routes>
  )
}
