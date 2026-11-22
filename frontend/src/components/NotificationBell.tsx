import { useState } from 'react'
import { Link } from 'react-router-dom'
import {
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'

import {
  getNotifications,
  getUnreadCount,
  markNotificationRead,
  type Notification,
} from '../api/notifications'
import { WatchControl } from './WatchControl'

function getNotificationMessage(
  notification: Notification,
): string {
  switch (notification.type) {
    case 'assigned':
      return 'You have an issue assignment update.'

    case 'status_changed':
      return 'The issue status has changed.'

    case 'comment':
      return 'A new comment was added.'

    case 'mention':
      return 'You were mentioned in a comment.'

    default:
      return 'An issue was updated.'
  }
}

export function NotificationBell() {
  const [isOpen, setIsOpen] = useState(false)
  const queryClient = useQueryClient()

  const countQuery = useQuery({
    queryKey: ['notifications', 'unread-count'],
    queryFn: getUnreadCount,
  })

  const notificationsQuery = useQuery({
    queryKey: ['notifications', 'list'],
    queryFn: getNotifications,
    enabled: isOpen,
  })

  const readMutation = useMutation({
    mutationFn: markNotificationRead,
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: ['notifications', 'list'],
        }),
        queryClient.invalidateQueries({
          queryKey: ['notifications', 'unread-count'],
        }),
      ])
    },
  })

  const unreadCount = countQuery.data?.unread_count ?? 0

  const notifications = notificationsQuery.data ?? []

  return (
    <section className="notification-area">
      <button
        type="button"
        className="notification-bell"
        aria-label="Notifications"
        aria-expanded={isOpen}
        aria-controls="notification-panel"
        onClick={() => setIsOpen((open) => !open)}
      >
        <span aria-hidden="true">🔔</span>

        {unreadCount > 0 && (
          <span className="notification-count">
            {unreadCount}
          </span>
        )}
      </button>

      {isOpen && (
        <div
          id="notification-panel"
          className="notification-panel"
          aria-label="Notification list"
        >
          <h2>Notifications</h2>

          {notificationsQuery.isPending && (
            <p>Loading notifications...</p>
          )}

          {notificationsQuery.isError && (
            <p role="alert">
              Unable to load notifications.
            </p>
          )}

          {notificationsQuery.isSuccess &&
            notifications.length === 0 && (
              <p>No notifications yet.</p>
            )}

          {notifications.map((notification) => (
            <article
              key={notification.id}
              className={`notification-item ${
                notification.read_at
                  ? ''
                  : 'notification-unread'
              }`}
            >
              <div>
                <Link
                  className="block text-inherit no-underline hover:underline focus-visible:underline"
                  to={`/issues/${encodeURIComponent(notification.issue_id)}`}
                  onClick={(event) => {
                    if (event.button === 0 && !event.altKey && !event.ctrlKey && !event.metaKey && !event.shiftKey) {
                      setIsOpen(false)
                    }
                  }}
                >
                  <strong>{notification.issue_key}</strong>
                  <p>{getNotificationMessage(notification)}</p>
                </Link>

                <small>
                  {new Date(
                    notification.created_at,
                  ).toLocaleString()}
                </small>
              </div>

              <div className="notification-actions">
                <WatchControl
                  issueId={notification.issue_id}
                />

                {!notification.read_at && (
                  <button
                    type="button"
                    disabled={readMutation.isPending}
                    onClick={() =>
                      readMutation.mutate(notification.id)
                    }
                  >
                    Mark as read
                  </button>
                )}
              </div>
            </article>
          ))}

          {readMutation.isError && (
            <p role="alert">
              Unable to mark notification as read.
            </p>
          )}
        </div>
      )}
    </section>
  )
}
