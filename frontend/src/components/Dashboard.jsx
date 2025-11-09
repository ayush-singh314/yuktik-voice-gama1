import { useNavigate } from 'react-router-dom'
import Calendar from './Calendar'

function Dashboard() {
  const navigate = useNavigate()

  const handleDateClick = (date) => {
    const dateStr = date.toISOString().split('T')[0]
    navigate(`/date/${dateStr}`)
  }

  return (
    <div className="container mx-auto px-4 py-8">
      <h1 className="text-3xl font-bold text-gray-800 mb-8 text-center">
        Dashboard
      </h1>
      <div className="bg-white rounded-lg shadow-lg p-6">
        <Calendar onDateClick={handleDateClick} />
      </div>
    </div>
  )
}

export default Dashboard

