import { useParams, useNavigate } from 'react-router-dom'
import useSWR from 'swr'
import { useEffect } from 'react'
import { format } from 'date-fns'
import socket from '../services/socket'

const fetcher = async (url) => {
  const res = await fetch(url)
  if (!res.ok) {
    throw new Error('Failed to fetch data')
  }
  return res.json()
}

function DateView() {
  const { date } = useParams()
  const navigate = useNavigate()

  const { data, error, isLoading, mutate } = useSWR(
    `/api/data?date=${date}`,
    fetcher,
    {
      revalidateOnFocus: true,
      revalidateOnReconnect: true,
    }
  )

  useEffect(() => {
    // Listen for db_update events and trigger re-fetch
    const handleDbUpdate = (event) => {
      const updateData = event.detail
      console.log('DB update received:', updateData)
      
      // Check if the update is for appointments table
      if (updateData.table === 'appointments') {
        const appointmentDate = updateData.data?.datetime?.split('T')[0]
        
        // If the appointment date matches current view, trigger re-fetch
        if (appointmentDate === date) {
          console.log('Appointment update matches current date, re-fetching...')
          mutate() // Trigger SWR revalidation
        }
      }
    }

    // Listen to custom event dispatched by socket.js
    window.addEventListener('db_update', handleDbUpdate)

    return () => {
      window.removeEventListener('db_update', handleDbUpdate)
    }
  }, [date, mutate])

  if (isLoading) {
    return (
      <div className="container mx-auto px-4 py-8">
        <div className="flex items-center justify-center min-h-screen">
          <div className="text-xl text-gray-600">Loading...</div>
        </div>
      </div>
    )
  }

  if (error) {
    return (
      <div className="container mx-auto px-4 py-8">
        <div className="bg-red-100 border border-red-400 text-red-700 px-4 py-3 rounded">
          Error loading data: {error.message}
        </div>
      </div>
    )
  }

  // Parse the date string properly to avoid timezone issues
  // The date comes in YYYY-MM-DD format from the URL params
  const formattedDate = date 
    ? (() => {
        // Parse the date string and create a date object in local timezone
        const [year, month, day] = date.split('-').map(Number)
        const dateObj = new Date(year, month - 1, day) // month is 0-indexed
        return format(dateObj, 'MMMM d, yyyy')
      })()
    : ''
  const appointments = data?.records || []

  return (
    <div className="container mx-auto px-4 py-8">
      <button
        onClick={() => navigate('/')}
        className="mb-6 px-4 py-2 bg-gray-500 text-white rounded hover:bg-gray-600 transition-colors"
      >
        ← Back to Calendar
      </button>

      <div className="bg-white rounded-lg shadow-lg p-6">
        <h1 className="text-3xl font-bold text-gray-800 mb-4">
          Appointments for {formattedDate}
        </h1>

        <div className="mt-6">
          {appointments.length > 0 ? (
            <div className="space-y-4">
              <h2 className="text-xl font-semibold text-gray-700 mb-4">
                Appointments ({appointments.length})
              </h2>
              <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                {appointments.map((appointment) => {
                  const appointmentDateTime = new Date(appointment.datetime)
                  const timeStr = format(appointmentDateTime, 'h:mm a')
                  
                  return (
                    <div
                      key={appointment.id}
                      className="bg-white border border-gray-200 rounded-lg shadow-md p-5 hover:shadow-lg transition-shadow"
                    >
                      <div className="flex items-start justify-between mb-3">
                        <div className="flex-1">
                          <h3 className="text-lg font-semibold text-gray-800 mb-1">
                            {appointment.patient_name}
                          </h3>
                          <p className="text-sm text-gray-600 mb-2">
                            {appointment.doctor}
                          </p>
                        </div>
                        <div className="bg-blue-100 text-blue-800 text-xs font-semibold px-2 py-1 rounded">
                          {timeStr}
                        </div>
                      </div>
                      
                      {appointment.phone && (
                        <div className="mb-2">
                          <p className="text-sm text-gray-600">
                            <span className="font-medium">Phone:</span> {appointment.phone}
                          </p>
                        </div>
                      )}
                      
                      {appointment.notes && (
                        <div className="mt-3 pt-3 border-t border-gray-200">
                          <p className="text-sm text-gray-700">
                            <span className="font-medium">Notes:</span> {appointment.notes}
                          </p>
                        </div>
                      )}
                      
                      <div className="mt-3 pt-3 border-t border-gray-200">
                        <p className="text-xs text-gray-500">
                          ID: {appointment.id}
                        </p>
                      </div>
                    </div>
                  )
                })}
              </div>
            </div>
          ) : (
            <div className="text-center py-12 text-gray-500">
              <p className="text-lg">No appointments scheduled for this date.</p>
              <p className="text-sm mt-2">
                Appointments will appear here when they're added to the database.
              </p>
            </div>
          )}
        </div>

        {data && (
          <div className="mt-6 p-4 bg-blue-50 rounded-lg">
            <p className="text-sm text-gray-600">
              <span className="font-semibold">Last updated:</span>{' '}
              {data.lastUpdated
                ? format(new Date(data.lastUpdated), 'MMM d, yyyy HH:mm:ss')
                : 'N/A'}
            </p>
          </div>
        )}
      </div>
    </div>
  )
}

export default DateView
