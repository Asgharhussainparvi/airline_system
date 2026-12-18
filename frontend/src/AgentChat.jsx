
import { useState } from 'react'
import ReactMarkdown from 'react-markdown'
import {
  Bot,
  User,
  Send,
  Sparkles,
  Plane,
  Clock,
  Luggage,
  ArrowRight,
  CheckCircle,
} from 'lucide-react'
import { timestamp, useResource } from './workspace-hooks'
import './AgentChat.css'

const suggestions = [
  'Find 5 cheapest economy flights from KHI to DXB on 2027-01-15, 1 adult.',
  'Find 3 cheapest flights from LHR to DXB for 20 February 2027.',
  'How can I search for flights using airport codes?',
]

function formatDateTime(value) {
  if (!value) return 'Time unavailable'

  const date = new Date(value)

  if (Number.isNaN(date.getTime())) return value

  return date.toLocaleString([], {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  })
}

function formatDuration(value) {
  if (!value) return 'Duration unavailable'

  const match = value.match(/^PT(?:(\d+)H)?(?:(\d+)M)?$/)

  if (!match) return value

  const hours = Number(match[1] || 0)
  const minutes = Number(match[2] || 0)

  if (hours && minutes) return `${hours}h ${minutes}m`
  if (hours) return `${hours}h`
  return `${minutes}m`
}

function FlightOfferCard({
  offer,
  selected,
  selecting,
  onSelect,
}) {
  const firstSegment = offer.segments?.[0]
  const lastSegment = offer.segments?.[offer.segments.length - 1]

  return (
    <div className={`flight-offer-card ${selected ? 'selected' : ''}`}>
      <div className="flight-offer-top">
        <div className="flight-offer-airline">
          <div className="flight-offer-icon">
            <Plane size={19} />
          </div>

          <div>
            <strong>{offer.airline || 'Airline not specified'}</strong>
            <small>
              {offer.stops === 0
                ? 'Non-stop flight'
                : `${offer.stops} stop${offer.stops === 1 ? '' : 's'}`}
            </small>
          </div>
        </div>

        <div className="flight-offer-price">
          <strong>
            {offer.price ?? 'Price unavailable'} {offer.currency || ''}
          </strong>
          <small>Test Mode offer</small>
        </div>
      </div>

      <div className="flight-offer-route">
        <div>
          <strong>{firstSegment?.origin || '—'}</strong>
          <small>{formatDateTime(firstSegment?.departure)}</small>
        </div>

        <div className="flight-offer-route-middle">
          <ArrowRight size={18} />
          <small>{formatDuration(firstSegment?.duration)}</small>
        </div>

        <div className="flight-offer-destination">
          <strong>{lastSegment?.destination || '—'}</strong>
          <small>{formatDateTime(lastSegment?.arrival)}</small>
        </div>
      </div>

      {offer.segments?.length > 0 && (
        <div className="flight-offer-segments">
          {offer.segments.map((segment, index) => (
            <div
              className="flight-offer-segment"
              key={`${offer.offer_id}-${index}`}
            >
              <span>
                {segment.marketing_airline || offer.airline || 'Airline'}
                {segment.flight_number ? ` · ${segment.flight_number}` : ''}
              </span>

              <span>
                {segment.origin || '—'} → {segment.destination || '—'}
              </span>
            </div>
          ))}
        </div>
      )}

      <div className="flight-offer-meta">
        <span>
          <Luggage size={15} />
          {offer.segments?.some(segment => segment.baggage?.length)
            ? offer.segments
                .flatMap(segment => segment.baggage || [])
                .map(item => {
                  const quantity = item.quantity ?? item.count
                  const type = item.type || 'baggage'
                  return quantity != null
                    ? `${quantity} ${type}`
                    : type
                })
                .join(', ')
            : 'Check baggage allowance'}
        </span>

        <span>
          <Clock size={15} />
          {offer.passenger_count || 1} passenger
          {(offer.passenger_count || 1) === 1 ? '' : 's'}
        </span>
      </div>

      <button
        type="button"
        className={`flight-select-button ${selected ? 'selected' : ''}`}
        onClick={() => onSelect(offer)}
        disabled={selecting || selected}
      >
        {selected ? (
          <>
            <CheckCircle size={17} />
            Flight Selected
          </>
        ) : selecting ? (
          'Selecting...'
        ) : (
          'Select This Flight'
        )}
      </button>
    </div>
  )
}

const initialMessages = [
    {
      role: 'assistant',
      content:
        'Hello! I am your Airline AI Assistant. I can help you search flights, compare available offers, and answer airline-related questions. How can I help you?',
    },
]

function AgentChat({ apiRequest }) {
  const [messages, setMessages] = useState(initialMessages)
  const [historyRevision, setHistoryRevision] = useState(0)
  const savedChats = useResource('/agent/conversations?page_size=5', historyRevision)
  const [resuming, setResuming] = useState(false)

  const [input, setInput] = useState('')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState('')
  const [conversationId, setConversationId] = useState(null)

  const [selectedOfferId, setSelectedOfferId] = useState(null)
  const [selectingOfferId, setSelectingOfferId] = useState(null)

  const [passengers, setPassengers] = useState([])
  const [savingPassengers, setSavingPassengers] = useState(false)
  const [bookingSummary, setBookingSummary] = useState(null)

  // Booking approval state
  const [bookingConfirmed, setBookingConfirmed] = useState(false)
  const [approvingBooking, setApprovingBooking] = useState(false)
  const [bookingResult, setBookingResult] = useState(null)

  const selectedOffer = messages
    .flatMap(message => message.offers || [])
    .find(offer => offer.offer_id === selectedOfferId)

  async function openConversation(id) {
    setError('')
    setResuming(true)
    try {
      const data = id ? await apiRequest('/agent/conversations/' + id) : null
      let summary = null
      if (data?.selected_offer_id) {
        try {
          summary = await apiRequest('/agent/conversations/' + id + '/booking-summary')
        } catch (issue) {
          if (issue.status !== 409) throw issue
        }
      }
      const previous = data?.messages?.length ? data.messages : initialMessages
      setMessages(data?.offers?.length ? [...previous, {
        role: 'assistant', content: 'Most recent flight search', offers: data.offers,
      }] : previous)
      setConversationId(id || null)
      setSelectedOfferId(summary ? data.selected_offer_id : null)
      setPassengers(summary?.passengers || [])
      setBookingSummary(summary)
      setBookingConfirmed(false)
      setBookingResult(null)
      setInput('')
    } catch (issue) {
      setError(issue.message)
    } finally {
      setResuming(false)
    }
  }

  function updatePassenger(index, field, value) {
    setPassengers(previous =>
      previous.map((passenger, passengerIndex) =>
        passengerIndex === index
          ? { ...passenger, [field]: value }
          : passenger
      )
    )
  }

  async function sendMessage(event) {
    event.preventDefault()

    const message = input.trim()

    if (!message || sending || resuming) return

    setMessages(previous => [
      ...previous,
      { role: 'user', content: message },
    ])

    setInput('')
    setError('')
    setSending(true)

    try {
      const previousOfferIds = messages
        .flatMap(item => item.offers || [])
        .map(offer => offer.offer_id)
        .sort()
        .join('|')

      const result = await apiRequest('/agent/chat', {
        method: 'POST',
        body: JSON.stringify({
          message,
          ...(conversationId
            ? { conversation_id: conversationId }
            : {}),
        }),
      })

      if (result.conversation_id) {
        setHistoryRevision(previous => previous + 1)
        setConversationId(result.conversation_id)
      }

      const nextOfferIds = (result.offers || [])
        .map(offer => offer.offer_id)
        .sort()
        .join('|')

      if (
        previousOfferIds &&
        nextOfferIds &&
        previousOfferIds !== nextOfferIds
      ) {
        setSelectedOfferId(null)
        setPassengers([])
        setBookingSummary(null)
        setBookingConfirmed(false)
        setBookingResult(null)
      }

      setMessages(previous => [
        ...previous,
        {
          role: 'assistant',
          content:
            result.response || 'The assistant returned an empty response.',
          offers: result.offers || [],
        },
      ])
    } catch (err) {
      setError(err.message || 'Unable to connect to the AI assistant.')
    } finally {
      setSending(false)
    }
  }

  async function selectOffer(offer) {
    if (!conversationId || selectingOfferId || savingPassengers || resuming) return

    setError('')
    setSelectingOfferId(offer.offer_id)

    try {
      await apiRequest(
        `/agent/conversations/${conversationId}/select-offer`,
        {
          method: 'POST',
          body: JSON.stringify({ offer_id: offer.offer_id }),
        },
      )

      setSelectedOfferId(offer.offer_id)
      setBookingSummary(null)
      setBookingConfirmed(false)
      setBookingResult(null)

      setPassengers(
        Array.from(
          { length: offer.passenger_count || 1 },
          () => ({
            given_name: '',
            family_name: '',
            born_on: '',
            title: '',
            gender: '',
            email: '',
            phone_number: '',
          })
        )
      )
    } catch (err) {
      setError(err.message || 'Unable to select this flight.')
    } finally {
      setSelectingOfferId(null)
    }
  }

  async function handlePassengerSubmit(event) {
    event.preventDefault()

    if (!conversationId || !selectedOffer) {
      setError('Please select a flight first.')
      return
    }

    setError('')
    setSavingPassengers(true)

    try {
      await apiRequest(
        `/agent/conversations/${conversationId}/passengers`,
        {
          method: 'POST',
          body: JSON.stringify({ passengers }),
        },
      )

      const summary = await apiRequest(
        `/agent/conversations/${conversationId}/booking-summary`,
      )

      setBookingSummary(summary)
      setBookingConfirmed(false)
      setBookingResult(null)
    } catch (err) {
      setError(err.message || 'Unable to save passenger details.')
    } finally {
      setSavingPassengers(false)
    }
  }

  async function handleBookingApproval() {
    if (!conversationId || !bookingSummary || !bookingConfirmed) {
      setError('Please review the booking and confirm before proceeding.')
      return
    }

    if (approvingBooking || bookingResult) return

    setError('')
    setApprovingBooking(true)

    try {
      const result = await apiRequest(
        `/agent/conversations/${conversationId}/approve-booking`,
        {
          method: 'POST',
          body: JSON.stringify({ confirm: true }),
        },
      )

      setBookingResult(result)
    } catch (err) {
      setError(err.message || 'Unable to create the test booking.')
    } finally {
      setApprovingBooking(false)
    }
  }

  return (
    <div className="agent-chat-page">
      <div className="agent-intro">
        <div className="agent-intro-icon">
          <Sparkles size={22} />
        </div>

        <div>
          <h2>Airline AI Assistant</h2>
          <p>
            Ask questions and search available flights using natural language.
          </p>
        </div>

      </div>

      <div className="filter-row">
        <label>Last 5 conversations
          <select value={conversationId || ''} disabled={resuming || sending || savingPassengers || approvingBooking || Boolean(selectingOfferId)}
            onChange={event => openConversation(event.target.value)}>
            <option value="">New conversation</option>
            {conversationId && !savedChats.data?.some(row => row.id === conversationId) && (
              <option value={conversationId}>Current conversation</option>
            )}
            {savedChats.data?.map(row => <option value={row.id} key={row.id}>{timestamp(row.updated_at)}</option>)}
          </select>
        </label>
        <button className="secondary-button" type="button" disabled={!conversationId || resuming || sending || savingPassengers || approvingBooking || Boolean(selectingOfferId)}
          onClick={() => openConversation('')}>New conversation</button>
      </div>
      <div className="panel agent-chat-panel">
        <div className="agent-chat-header">
          <div className="agent-avatar">
            <Bot size={21} />
          </div>

          <div>
            <strong>Airline Assistant</strong>
            <small>
              <span className="online-dot" /> AI assistant available
            </small>
          </div>
        </div>

        <div className="agent-messages">
          {messages.map((message, index) => (
            <div
              className={`agent-message ${message.role}`}
              key={`${index}-${message.role}`}
            >
              <div className="agent-message-avatar">
                {message.role === 'assistant'
                  ? <Bot size={18} />
                  : <User size={18} />}
              </div>

              <div className="agent-message-content">
                <div className="agent-message-label">
                  {message.role === 'assistant' ? 'AI Assistant' : 'You'}
                </div>

                <div className="agent-message-text">
                  {message.role === 'assistant' ? (
                    <ReactMarkdown disallowedElements={['img']}>{message.content}</ReactMarkdown>
                  ) : (
                    message.content
                  )}
                </div>

                {message.offers?.length > 0 && (
                  <div className="flight-offers-list">
                    <div className="flight-offers-heading">
                      <Plane size={18} />
                      <strong>Available Flight Offers</strong>
                      <span>{message.offers.length} offers</span>
                    </div>

                    {message.offers.map(offer => (
                      <FlightOfferCard
                        key={offer.offer_id}
                        offer={offer}
                        selected={selectedOfferId === offer.offer_id}
                        selecting={selectingOfferId === offer.offer_id}
                        onSelect={selectOffer}
                      />
                    ))}
                  </div>
                )}
              </div>
            </div>
          ))}

          {sending && (
            <div className="agent-message assistant">
              <div className="agent-message-avatar">
                <Bot size={18} />
              </div>

              <div className="agent-message-content">
                <div className="agent-message-label">AI Assistant</div>
                <div className="agent-typing">
                  Searching and preparing a response...
                </div>
              </div>
            </div>
          )}
        </div>

        {error && (
          <div className="alert error-alert agent-error">
            {error}
          </div>
        )}

        {selectedOfferId && (
          <div className="agent-selection-notice">
            <CheckCircle size={17} />
            Flight offer selected. Passenger details are ready.
          </div>
        )}

        {selectedOffer && !bookingSummary && (
          <form
            className="agent-passenger-form"
            onSubmit={handlePassengerSubmit}
          >
            <div className="agent-form-heading">
              <h3>Passenger Details</h3>
              <p>
                Enter details for {passengers.length} passenger(s).
                All fields except title and gender are required.
              </p>
            </div>

            {passengers.map((passenger, index) => (
              <div className="agent-passenger-card" key={index}>
                <h4>Passenger {index + 1}</h4>

                <div className="agent-passenger-grid">
                  <label>
                    First Name *
                    <input
                      required
                      maxLength={100}
                      value={passenger.given_name}
                      onChange={event =>
                        updatePassenger(index, 'given_name', event.target.value)
                      }
                    />
                  </label>

                  <label>
                    Last Name *
                    <input
                      required
                      maxLength={100}
                      value={passenger.family_name}
                      onChange={event =>
                        updatePassenger(index, 'family_name', event.target.value)
                      }
                    />
                  </label>

                  <label>
                    Date of Birth *
                    <input
                      required
                      type="date"
                      max={new Date().toISOString().split('T')[0]}
                      value={passenger.born_on}
                      onChange={event =>
                        updatePassenger(index, 'born_on', event.target.value)
                      }
                    />
                  </label>

                  <label>
                    Title
                    <select
                      value={passenger.title}
                      onChange={event =>
                        updatePassenger(index, 'title', event.target.value)
                      }
                    >
                      <option value="">Select title</option>
                      <option value="mr">Mr</option>
                      <option value="ms">Ms</option>
                      <option value="mrs">Mrs</option>
                      <option value="miss">Miss</option>
                    </select>
                  </label>

                  <label>
                    Gender
                    <select
                      value={passenger.gender}
                      onChange={event =>
                        updatePassenger(index, 'gender', event.target.value)
                      }
                    >
                      <option value="">Select gender</option>
                      <option value="m">Male</option>
                      <option value="f">Female</option>
                    </select>
                  </label>

                  <label>
                    Email *
                    <input
                      required
                      type="email"
                      value={passenger.email}
                      onChange={event =>
                        updatePassenger(index, 'email', event.target.value)
                      }
                    />
                  </label>

                  <label className="agent-passenger-full">
                    Phone Number *
                    <input
                      required
                      type="tel"
                      maxLength={40}
                      placeholder="+923001234567"
                      value={passenger.phone_number}
                      onChange={event =>
                        updatePassenger(index, 'phone_number', event.target.value)
                      }
                    />
                  </label>
                </div>
              </div>
            ))}

            <button
              type="submit"
              className="primary-button"
              disabled={savingPassengers}
            >
              {savingPassengers
                ? 'Saving Details...'
                : 'Save Passenger Details'}
            </button>
          </form>
        )}

        {bookingSummary && (
          <div className="agent-booking-summary">
            <h3>Review Booking Details</h3>

            <div className="agent-summary-flight">
              <strong>{bookingSummary.offer.airline}</strong>

              <p>
                {bookingSummary.offer.price} {bookingSummary.offer.currency}
              </p>

              <p>
                {bookingSummary.offer.stops === 0
                  ? 'Non-stop flight'
                  : `${bookingSummary.offer.stops} stop(s)`}
              </p>

              {bookingSummary.offer.segments.map((segment, index) => (
                <p key={index}>
                  {segment.origin} → {segment.destination}
                  {' · '}
                  {segment.flight_number || 'Flight details'}
                </p>
              ))}
            </div>

            <h4>Passengers</h4>

            {bookingSummary.passengers.map((passenger, index) => (
              <div className="agent-summary-passenger" key={index}>
                <strong>
                  {passenger.given_name} {passenger.family_name}
                </strong>

                <p>Date of birth: {passenger.born_on}</p>
                <p>Email: {passenger.email}</p>
                <p>Phone: {passenger.phone_number}</p>
              </div>
            ))}

            <p className="agent-summary-notice">
              {bookingSummary.message}
            </p>

            {!bookingResult && (
              <div className="agent-approval-section">
                <label className="agent-approval-checkbox">
                  <input
                    type="checkbox"
                    checked={bookingConfirmed}
                    onChange={event =>
                      setBookingConfirmed(event.target.checked)
                    }
                    disabled={approvingBooking}
                  />
                  I have reviewed the flight and passenger details and approve
                  creating this test booking.
                </label>

                <button
                  type="button"
                  className="primary-button"
                  onClick={handleBookingApproval}
                  disabled={!bookingConfirmed || approvingBooking}
                >
                  {approvingBooking
                    ? 'Creating Test Booking...'
                    : 'Confirm & Create Test Booking'}
                </button>

                <p className="agent-summary-notice">
                  This action creates a Duffel Test Mode hold order.
                  It does not make a real payment or issue a real ticket.
                </p>
              </div>
            )}

            {bookingResult && (
              <div className="agent-booking-result">
                <h3>
                  <CheckCircle size={19} />
                  Test Booking Created
                </h3>

                <p>
                  <strong>Booking ID:</strong> {bookingResult.booking_id}
                </p>

                <p>
                  <strong>Provider Reference:</strong>{' '}
                  {bookingResult.provider_reference || 'Not provided'}
                </p>

                <p>
                  <strong>Status:</strong> {bookingResult.status}
                </p>

                <p>
                  <strong>Total Amount:</strong>{' '}
                  {bookingResult.total_amount} {bookingResult.currency}
                </p>

                <p>
                  <strong>Mode:</strong>{' '}
                  {bookingResult.live_mode ? 'Live' : 'Test'}
                </p>

                <p className="agent-summary-notice">
                  {bookingResult.message}
                </p>
              </div>
            )}
          </div>
        )}

        {messages.length === 1 && (
          <div className="agent-suggestions">
            <span>Try asking</span>

            {suggestions.map(suggestion => (
              <button
                type="button"
                key={suggestion}
                onClick={() => setInput(suggestion)}
                disabled={sending}
              >
                {suggestion}
              </button>
            ))}
          </div>
        )}

        <form className="agent-input-form" onSubmit={sendMessage}>
          <textarea
            value={input}
            onChange={event => setInput(event.target.value)}
            placeholder="Ask me to search flights or compare offers..."
            rows={2}
            maxLength={4000}
            disabled={sending}
            onKeyDown={event => {
              if (event.key === 'Enter' && !event.shiftKey) {
                event.preventDefault()
                event.currentTarget.form.requestSubmit()
              }
            }}
          />

          <button
            type="submit"
            className="primary-button agent-send-button"
            disabled={sending || !input.trim()}
            aria-label="Send message"
          >
            <Send size={17} />
            {sending ? 'Sending...' : 'Send'}
          </button>
        </form>

        <p className="agent-disclaimer">
          Flight searches and booking demonstrations use Duffel Test Mode.
          Test bookings do not represent real ticket issuance or payment.
        </p>
      </div>
    </div>
  )
}

export default AgentChat
