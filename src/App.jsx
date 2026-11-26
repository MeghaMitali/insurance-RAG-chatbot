import { useEffect, useMemo, useState } from 'react'
import {
  ArrowDownToLine, ArrowRight, Bell, Check, ChevronDown, ChevronRight,
  CircleHelp, Clock3, FileText, HeartPulse, Home, LayoutDashboard, LifeBuoy,
  Menu, MessageCircle, Plus, Search, Send, Shield, ShieldCheck, Sparkles,
  Ticket, X, CarFront, MoreHorizontal,
} from 'lucide-react'
import './App.css'

const initialPolicies = [
  { id: 'POL-248901', type: 'Auto insurance', name: '2022 Volvo XC60', icon: CarFront, coverage: '$50,000', premium: '$128.50', due: 'Dec 14, 2026', status: 'Active', tint: 'lavender' },
  { id: 'POL-248877', type: 'Home insurance', name: '18 Willow Creek Rd', icon: Home, coverage: '$420,000', premium: '$96.00', due: 'Jan 08, 2027', status: 'Active', tint: 'mint' },
  { id: 'POL-248552', type: 'Life insurance', name: 'Term Life · 20 years', icon: HeartPulse, coverage: '$250,000', premium: '$42.75', due: 'Dec 02, 2026', status: 'Active', tint: 'peach' },
]

const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

function toTicketView(ticket) {
  return {
    id: ticket.ticket_number,
    ticketId: ticket.id,
    subject: ticket.subject,
    category: ticket.category,
    date: new Intl.DateTimeFormat('en-US', { month: 'short', day: '2-digit', year: 'numeric' }).format(new Date(ticket.created_at)),
    status: ticket.status.replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase()),
    detail: ticket.details,
  }
}

const policyTypes = [
  { name: 'Auto', description: 'Coverage for the road ahead', icon: CarFront, price: 'From $68/mo' },
  { name: 'Home', description: 'Protect the place you call home', icon: Home, price: 'From $42/mo' },
  { name: 'Life', description: 'Financial security for your family', icon: HeartPulse, price: 'From $24/mo' },
  { name: 'Renters', description: 'Coverage for your belongings', icon: Shield, price: 'From $12/mo' },
]

function App() {
  const [activePage, setActivePage] = useState('Overview')
  const [policies, setPolicies] = useState(initialPolicies)
  const [tickets, setTickets] = useState([])
  const [modal, setModal] = useState('')
  const [selectedType, setSelectedType] = useState('')
  const [chatOpen, setChatOpen] = useState(false)
  const [chatText, setChatText] = useState('')
  const [chatMessages, setChatMessages] = useState([{ from: 'agent', text: 'Hi Jamie! 👋 Ask me about your insurance documents, claims, or coverage.' }])
  const [chatConversationId, setChatConversationId] = useState(() => localStorage.getItem('insurance-rag-conversation-id') || '')
  const [chatSending, setChatSending] = useState(false)
  const [chatError, setChatError] = useState('')
  const [paymentStatuses, setPaymentStatuses] = useState([])
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)
  const [ticketSubject, setTicketSubject] = useState('')
  const [ticketCategory, setTicketCategory] = useState('Policy question')
  const [ticketDetails, setTicketDetails] = useState('')
  const [search, setSearch] = useState('')

  useEffect(() => {
    let active = true
    Promise.all([
      fetch(`${API_BASE_URL}/tickets`),
      fetch(`${API_BASE_URL}/payments`),
    ]).then(async ([ticketResponse, paymentResponse]) => {
      if (!ticketResponse.ok || !paymentResponse.ok) throw new Error('Could not load saved account records.')
      const [savedTickets, savedPayments] = await Promise.all([ticketResponse.json(), paymentResponse.json()])
      if (active) {
        setTickets(savedTickets.map(toTicketView))
        setPaymentStatuses(savedPayments)
      }
    }).catch((error) => console.error(error))
    return () => { active = false }
  }, [])

  useEffect(() => {
    if (!chatConversationId) return undefined
    let active = true
    fetch(`${API_BASE_URL}/conversations/${chatConversationId}`)
      .then((response) => {
        if (response.status === 404) return null
        if (!response.ok) throw new Error('Could not restore the saved conversation.')
        return response.json()
      })
      .then((conversation) => {
        if (active && conversation?.messages?.length) {
          setChatMessages(conversation.messages.map((message) => ({
            from: message.role === 'user' ? 'you' : 'agent',
            text: message.content,
            sources: message.sources || [],
          })))
        }
      })
      .catch((error) => console.error(error))
    return () => { active = false }
  }, [chatConversationId])

  const filteredPolicies = useMemo(() => policies.filter((policy) => `${policy.type} ${policy.name} ${policy.id}`.toLowerCase().includes(search.toLowerCase())), [policies, search])
  const navigate = (page) => { setActivePage(page); setModal(''); setMobileMenuOpen(false) }
  const startApplication = (type) => { setSelectedType(type); setModal('application') }
  const submitApplication = (event) => {
    event.preventDefault()
    const type = selectedType || 'Auto'
    const icon = policyTypes.find((item) => item.name === type)?.icon || Shield
    setPolicies((current) => [{ id: `POL-${Math.floor(100000 + Math.random() * 899999)}`, type: `${type} insurance`, name: 'New application', icon, coverage: 'To be determined', premium: 'Quote pending', due: '—', status: 'In review', tint: 'lavender' }, ...current])
    setModal('application-success')
  }
  const submitTicket = async (event) => {
    event.preventDefault()
    try {
      const response = await fetch(`${API_BASE_URL}/tickets`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          subject: ticketSubject,
          category: ticketCategory,
          details: ticketDetails,
          conversation_id: chatConversationId || null,
        }),
      })
      if (!response.ok) throw new Error((await response.json()).detail || 'Ticket could not be saved.')
      const savedTicket = await response.json()
      setTickets((current) => [toTicketView(savedTicket), ...current])
      setTicketSubject(''); setTicketDetails(''); setModal('ticket-success')
    } catch (error) {
      window.alert(error.message || 'Ticket could not be saved. Check that the backend and database are running.')
    }
  }
  const sendChat = async (event) => {
    event.preventDefault()
    if (!chatText.trim() || chatSending) return
    const message = chatText.trim()
    setChatMessages((current) => [...current, { from: 'you', text: message }])
    setChatText('')
    setChatSending(true)
    setChatError('')
    const conversationId = chatConversationId || crypto.randomUUID()
    localStorage.setItem('insurance-rag-conversation-id', conversationId)
    try {
      const response = await fetch(`${API_BASE_URL}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question: message, conversation_id: conversationId }),
      })
      const payload = await response.json()
      if (!response.ok) throw new Error(payload.detail || 'The assistant could not answer right now.')
      setChatConversationId(payload.conversation_id)
      localStorage.setItem('insurance-rag-conversation-id', payload.conversation_id)
      setChatMessages((current) => [...current, { from: 'agent', text: payload.answer, sources: payload.sources || [] }])
    } catch (error) {
      setChatConversationId(conversationId)
      setChatError(error.message || 'Could not reach the assistant. Check that the backend and database are running.')
    } finally {
      setChatSending(false)
    }
  }

  const menuItems = [
    { label: 'Overview', icon: LayoutDashboard }, { label: 'My policies', icon: ShieldCheck, count: policies.length },
    { label: 'Get a quote', icon: Plus }, { label: 'Support tickets', icon: Ticket, count: tickets.filter((ticket) => ticket.status !== 'Resolved').length },
  ]

  return (
    <div className="portal">
      <aside className={`sidebar ${mobileMenuOpen ? 'mobile-open' : ''}`}>
        <a className="brand" href="#overview" onClick={() => navigate('Overview')}><span className="brand-icon"><ShieldCheck size={21} strokeWidth={2.2} /></span><span>everwell<span className="brand-period">.</span></span></a>
        <div className="workspace-label">YOUR ACCOUNT</div>
        <nav className="side-nav" aria-label="Main navigation">
          {menuItems.map(({ label, icon: Icon, count }) => <button key={label} className={`side-link ${activePage === label ? 'selected' : ''}`} onClick={() => label === 'Get a quote' ? (setActivePage(label), setModal('quote')) : navigate(label)}><Icon size={18} /><span>{label}</span>{count !== undefined && <span className="nav-count">{count}</span>}</button>)}
        </nav>
        <div className="sidebar-help"><div className="help-icon"><CircleHelp size={18} /></div><strong>Need a hand?</strong><p>Our team is here for you, every step of the way.</p><button onClick={() => setChatOpen(true)}>Chat with us <ArrowRight size={14} /></button></div>
        <div className="sidebar-bottom"><button className="side-link" onClick={() => setChatOpen(true)}><LifeBuoy size={18} /><span>Help & support</span></button><button className="account"><span className="account-avatar">JM</span><span className="account-info"><strong>Jamie Morgan</strong><small>Personal account</small></span><MoreHorizontal size={19} /></button></div>
      </aside>

      <main className="main-area">
        <header className="topbar"><button className="mobile-menu" aria-label="Toggle navigation menu" onClick={() => setMobileMenuOpen((open) => !open)}><Menu size={21} /></button><div className="breadcrumb">My account <ChevronRight size={14} /> <span>{activePage}</span></div><div className="top-actions"><button className="top-icon" aria-label="Notifications"><Bell size={18} /><i /></button><span className="top-divider"/><button className="top-profile"><span className="account-avatar">JM</span><ChevronDown size={15} /></button></div></header>
        <div className="page-content">
          {activePage === 'Overview' && <>
            <section className="welcome-row"><div><div className="eyebrow">MONDAY, NOVEMBER 25, 2026</div><h1>Good morning, Jamie <span className="wave">✳</span></h1><p className="welcome-subtitle">Here’s what’s happening with your coverage.</p></div><button className="button primary" onClick={() => setModal('quote')}><Plus size={17} /> Explore coverage</button></section>
            <section className="hero-card"><div className="hero-copy"><span className="hero-tag"><Sparkles size={13} /> YOUR COVERAGE, SIMPLIFIED</span><h2>Peace of mind looks<br />good on you.</h2><p>All your protection, in one thoughtful place. We’re here whenever you need us.</p><button className="hero-link" onClick={() => navigate('My policies')}>Explore your coverage <ArrowRight size={16} /></button></div><div className="hero-art" aria-hidden="true"><div className="sun-orbit orbit-one"/><div className="sun-orbit orbit-two"/><div className="sun"><ShieldCheck size={54} strokeWidth={1.4}/></div><span className="art-sparkle sparkle-one">✳</span><span className="art-sparkle sparkle-two">✦</span><span className="art-dot dot-one"/><span className="art-dot dot-two"/></div></section>
            <section className="metric-row"><article className="metric-card"><div className="metric-top"><span>Policies protecting you</span><span className="metric-icon lilac"><ShieldCheck size={17}/></span></div><strong>{policies.length.toString().padStart(2, '0')} <small>active</small></strong><div className="metric-note"><span className="green-dot"/> Your coverage is up to date</div></article><article className="metric-card"><div className="metric-top"><span>Latest payment status</span><span className="metric-icon peach"><Clock3 size={17}/></span></div><strong>{paymentStatuses[0]?.status || '—'}</strong><div className="metric-note">{paymentStatuses[0] ? `${paymentStatuses[0].payment_reference} · ${paymentStatuses[0].currency} ${paymentStatuses[0].amount ?? ''}` : 'No payment status records yet'}</div></article><article className="metric-card"><div className="metric-top"><span>Support requests</span><span className="metric-icon mint"><MessageCircle size={17}/></span></div><strong>{tickets.filter((ticket) => !['Resolved', 'Closed'].includes(ticket.status)).length.toString().padStart(2, '0')} <small>open</small></strong><div className="metric-note"><button className="inline-link" onClick={() => navigate('Support tickets')}>See your ticket updates <ArrowRight size={13}/></button></div></article></section>
            <section className="section-heading"><div><div className="eyebrow">YOUR COVERAGE</div><h2>Policies that have your back</h2></div><button className="text-link" onClick={() => navigate('My policies')}>View all policies <ArrowRight size={15}/></button></section>
            <PolicyList policies={policies.slice(0, 3)} onView={() => navigate('My policies')} />
            <section className="bottom-grid"><article className="quick-card"><div className="quick-icon"><FileText size={19}/></div><div><h3>Need to make a change?</h3><p>Update your details or ask us a question.</p></div><button aria-label="Raise a support ticket" onClick={() => setModal('ticket')}><ArrowRight size={17}/></button></article><article className="quote-card"><div><span className="eyebrow">LIFE CHANGES. WE GET IT.</span><h3>Looking for a little<br/>extra protection?</h3><button className="text-link" onClick={() => setModal('quote')}>Find your coverage <ArrowRight size={14}/></button></div><div className="quote-decoration"><Shield size={42}/><span>✦</span></div></article></section>
          </>}
          {activePage === 'My policies' && <><PageTitle eyebrow="YOUR COVERAGE" title="My policies" description="A clear view of the coverage you count on." action={<button className="button primary" onClick={() => setModal('quote')}><Plus size={17}/> Get a quote</button>} /><div className="searchbar"><Search size={17}/><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search by policy, type, or item..." /></div><PolicyList policies={filteredPolicies} detailed onView={(policy) => setModal(`policy:${policy.id}`)} /></>}
          {activePage === 'Get a quote' && <><PageTitle eyebrow="FIND YOUR FIT" title="Coverage for real life" description="Choose a policy type to start a no-pressure application." /><PolicyTypeGrid onSelect={startApplication} /></>}
          {activePage === 'Support tickets' && <><PageTitle eyebrow="WE’RE ON IT" title="Support tickets" description="Track your requests and see the latest updates." action={<button className="button primary" onClick={() => setModal('ticket')}><Plus size={17}/> Raise a ticket</button>} /><div className="ticket-summary"><div><strong>{tickets.length}</strong><span>Total requests</span></div><div><strong>{tickets.filter((ticket) => ticket.status === 'In Progress' || ticket.status === 'Open').length}</strong><span>Being worked on</span></div><div><strong>{tickets.filter((ticket) => ticket.status === 'Resolved').length}</strong><span>Resolved</span></div></div><div className="ticket-list">{tickets.map((ticket) => <article className="ticket-card" key={ticket.id}><div className="ticket-symbol"><Ticket size={19}/></div><div className="ticket-main"><div className="ticket-title-row"><h3>{ticket.subject}</h3><StatusPill status={ticket.status}/></div><div className="ticket-meta"><span>{ticket.id}</span><i/> <span>{ticket.category}</span><i/> <span>{ticket.date}</span></div><p>{ticket.detail}</p></div><ChevronRight size={18} className="ticket-chevron"/></article>)}</div><button className="button secondary ticket-cta" onClick={() => setModal('ticket')}><Plus size={16}/> Create a new request</button></>}
        </div>
      </main>

      <button className={`chat-launcher ${chatOpen ? 'is-hidden' : ''}`} onClick={() => setChatOpen(true)} aria-label="Chat with Everwell support"><MessageCircle size={20}/><span>Chat with us</span><span className="online-dot"/></button>
      {chatOpen && <aside className="chat-panel" aria-label="Support chat"><header className="chat-header"><div className="chat-agent-avatar"><HeadphonesIcon/><i/></div><div><strong>Everwell support</strong><small><span className="green-dot"/> AI answers grounded in policy documents</small></div><button className="chat-close" onClick={() => setChatOpen(false)} aria-label="Close chat"><X size={19}/></button></header><div className="chat-context">Your conversation is saved so you can return to it later.</div><div className="chat-messages">{chatMessages.map((message, index) => <div key={`${message.from}-${index}`} className={`chat-bubble ${message.from}`}><span>{message.text}</span>{message.sources?.length > 0 && <small className="chat-sources">Sources: {message.sources.map((source) => `${source.filename}${source.page ? `, p. ${source.page}` : ''}`).join(' · ')}</small>}</div>)}{chatSending && <div className="chat-bubble agent">Searching your policy documents…</div>}{chatError && <div className="chat-error" role="alert">{chatError}</div>}</div><form className="chat-compose" onSubmit={sendChat}><input aria-label="Your message" placeholder="Ask about your coverage..." value={chatText} onChange={(event) => setChatText(event.target.value)} disabled={chatSending}/><button type="submit" aria-label="Send message" disabled={!chatText.trim() || chatSending}><Send size={17}/></button></form></aside>}

      {modal && <Modal onClose={() => setModal('')}>
        {modal === 'quote' && <><ModalHeading eyebrow="PERSONALIZED COVERAGE" title="What would you like to protect?" description="Pick a policy type and we’ll help you find the right fit." onClose={() => setModal('')}/><PolicyTypeGrid onSelect={startApplication} compact /></>}
        {modal === 'application' && <><ModalHeading eyebrow="LET’S GET STARTED" title={`Your ${selectedType.toLowerCase()} coverage`} description="A few details are all we need to prepare your personalized quote." onClose={() => setModal('')}/><form className="modal-form" onSubmit={submitApplication}><label>Full name<input required defaultValue="Jamie Morgan"/></label><label>Email address<input required type="email" defaultValue="jamie.morgan@email.com"/></label><label>ZIP code<input required inputMode="numeric" placeholder="e.g. 94103" minLength="5"/></label><label>Anything we should know? <span className="optional">Optional</span><textarea rows="3" placeholder={`Tell us a little about your ${selectedType.toLowerCase()} coverage needs...`}/></label><div className="form-footnote"><ShieldCheck size={15}/> Your information is private and secure.</div><button className="button primary full" type="submit">Request my quote <ArrowRight size={16}/></button></form></>}
        {modal === 'ticket' && <><ModalHeading eyebrow="HERE TO HELP" title="Raise a support ticket" description="Tell us what’s on your mind. We’ll take it from here." onClose={() => setModal('')}/><form className="modal-form" onSubmit={submitTicket}><label>What can we help with?<input required value={ticketSubject} onChange={(event) => setTicketSubject(event.target.value)} placeholder="Short summary of your request"/></label><label>Request type<select value={ticketCategory} onChange={(event) => setTicketCategory(event.target.value)}><option>Policy question</option><option>Update my policy</option><option>Billing & payments</option><option>Make a claim</option><option>Other</option></select></label><label>Details<textarea required rows="4" value={ticketDetails} onChange={(event) => setTicketDetails(event.target.value)} placeholder="Share any details that will help us support you..."/></label><button className="button primary full" type="submit">Submit ticket <ArrowRight size={16}/></button></form></>}
        {modal === 'ticket-success' && <SuccessMessage title="Your request is in good hands." message="We’ve created your support ticket. You can follow updates in your Support tickets." action="View my tickets" onAction={() => navigate('Support tickets')} onClose={() => setModal('')}/>}
        {modal === 'application-success' && <SuccessMessage title="Your next chapter starts here." message="Your quote request is in review. We’ve added it to your policies so you can keep track." action="View my policies" onAction={() => navigate('My policies')} onClose={() => setModal('')}/>}
        {modal.startsWith('policy:') && <PolicyDetails policy={policies.find((policy) => policy.id === modal.slice(7))} onClose={() => setModal('')} onTicket={() => setModal('ticket')} />}
      </Modal>}
    </div>
  )
}

function Modal({ children, onClose }) {
  return <div className="modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose() }}><section className="modal-card" role="dialog" aria-modal="true">{children}</section></div>
}

function PolicyList({ policies, detailed = false, onView }) {
  if (!policies.length) return <div className="empty-state"><ShieldCheck size={24}/><h3>No matching policies</h3><p>Try a different search or explore coverage options.</p></div>
  return <div className="policy-list">{policies.map((policy) => { const Icon = policy.icon; return <article className="policy-card" key={policy.id}><div className={`policy-icon ${policy.tint}`}><Icon size={21}/></div><div className="policy-info"><div className="policy-name-row"><div><span className="policy-type">{policy.type}</span><h3>{policy.name}</h3></div><StatusPill status={policy.status}/></div><div className="policy-meta"><span>{policy.id}</span>{detailed && <><i/><span>Coverage <b>{policy.coverage}</b></span><i/><span>Premium <b>{policy.premium}/mo</b></span><i/><span>Next payment <b>{policy.due}</b></span></>}</div></div><button className="policy-arrow" onClick={() => onView(policy)} aria-label={`View ${policy.type} details`}><ChevronRight size={18}/></button></article>})}</div>
}

function PolicyTypeGrid({ onSelect, compact = false }) { return <div className={`type-grid ${compact ? 'compact' : ''}`}>{policyTypes.map(({ name, description, icon: Icon, price }) => <button key={name} className="type-card" onClick={() => onSelect(name)}><span className="type-icon"><Icon size={21}/></span><span className="type-copy"><strong>{name}</strong><small>{description}</small><em>{price}</em></span><ArrowRight size={17} className="type-arrow"/></button>)}</div> }
function PageTitle({ eyebrow, title, description, action }) { return <section className="subpage-heading"><div><div className="eyebrow">{eyebrow}</div><h1>{title}</h1><p>{description}</p></div>{action}</section> }
function StatusPill({ status }) { return <span className={`status-pill ${status.toLowerCase().replaceAll(' ', '-')}`}><i/>{status}</span> }
function ModalHeading({ eyebrow, title, description, onClose }) { return <div className="modal-heading"><button className="modal-close" onClick={onClose} aria-label="Close"><X size={19}/></button><div className="eyebrow">{eyebrow}</div><h2>{title}</h2><p>{description}</p></div> }
function SuccessMessage({ title, message, action, onAction, onClose }) { return <div className="success-message"><button className="modal-close" onClick={onClose} aria-label="Close"><X size={19}/></button><div className="success-mark"><Check size={24}/></div><div className="eyebrow">ALL SET</div><h2>{title}</h2><p>{message}</p><button className="button primary full" onClick={onAction}>{action} <ArrowRight size={16}/></button></div> }
function PolicyDetails({ policy, onClose, onTicket }) { if (!policy) return null; const Icon = policy.icon; return <><ModalHeading eyebrow="POLICY DETAILS" title={policy.type} description={policy.name} onClose={onClose}/><div className="detail-summary"><div className={`policy-icon ${policy.tint}`}><Icon size={22}/></div><div><strong>{policy.id}</strong><StatusPill status={policy.status}/></div></div><div className="detail-grid"><div><small>Coverage amount</small><strong>{policy.coverage}</strong></div><div><small>Monthly premium</small><strong>{policy.premium}</strong></div><div><small>Next payment</small><strong>{policy.due}</strong></div><div><small>Policy status</small><strong>{policy.status}</strong></div></div><div className="detail-actions"><button className="button secondary" onClick={onTicket}><MessageCircle size={16}/> Ask us a question</button><button className="button primary" onClick={() => window.print()}><ArrowDownToLine size={16}/> Save details</button></div></> }
function HeadphonesIcon() { return <LifeBuoy size={19}/> }

export default App
