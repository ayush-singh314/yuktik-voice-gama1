import { io } from 'socket.io-client'

const socket = io('http://localhost:8000', {
  transports: ['polling', 'websocket'],  // Try polling first, then upgrade to websocket
  autoConnect: true,
  withCredentials: false,  // Set to false when using "*" CORS
  reconnection: true,
  reconnectionDelay: 1000,
  reconnectionAttempts: 5,
  forceNew: false,
})

socket.on('connect', () => {
  console.log('Socket connected to http://localhost:8000')
})

socket.on('disconnect', () => {
  console.log('Socket disconnected')
})

socket.on('connect_error', (error) => {
  console.error('Socket connection error:', error)
})

socket.on('db_update', (data) => {
  console.log('DB Updated:', data)
  // Dispatch custom event for components to listen to
  window.dispatchEvent(new CustomEvent('db_update', { detail: data }))
})

export default socket
export { socket }

