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

const NOTIFICATION_REFRESH_MS = 5_000
const NOTIFICATION_LIST_KEY = ['notifications', 'list']
const NOTIFICATION_COUNT_KEY = ['notifications', 'unread-count']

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
    queryKey: NOTIFICATION_COUNT_KEY,
    queryFn: getUnreadCount,
    refetchInterval: NOTIFICATION_REFRESH_MS,
    refetchIntervalInBackground: false,
  })

  const notificationsQuery = useQuery({
    queryKey: NOTIFICATION_LIST_KEY,
    queryFn: async () => (await getNotifications()).filter((notification) => !notification.read_at),
    enabled: isOpen,
    refetchInterval: isOpen ? NOTIFICATION_REFRESH_MS : false,
    refetchIntervalInBackground: false,
  })

  const readMutation = useMutation({
    mutationFn: markNotificationRead,
    onMutate: async (notificationId) => {
      await Promise.all([
        queryClient.cancelQueries({ queryKey: NOTIFICATION_LIST_KEY }),
        queryClient.cancelQueries({ queryKey: NOTIFICATION_COUNT_KEY }),
      ])
      const previousNotifications = queryClient.getQueryData<Notification[]>(NOTIFICATION_LIST_KEY)
      const previousCount = queryClient.getQueryData<{ unread_count: number }>(NOTIFICATION_COUNT_KEY)
      queryClient.setQueryData<Notification[]>(NOTIFICATION_LIST_KEY, (current) =>
        current?.filter((notification) => notification.id !== notificationId),
      )
      queryClient.setQueryData<{ unread_count: number }>(NOTIFICATION_COUNT_KEY, (current) =>
        current ? { unread_count: Math.max(0, current.unread_count - 1) } : current,
      )
      return { previousNotifications, previousCount }
    },
    onError: (_error, _notificationId, context) => {
      if (context?.previousNotifications) {
        queryClient.setQueryData(NOTIFICATION_LIST_KEY, context.previousNotifications)
      }
      if (context?.previousCount) {
        queryClient.setQueryData(NOTIFICATION_COUNT_KEY, context.previousCount)
      }
    },
    onSuccess: async () => {
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: NOTIFICATION_LIST_KEY,
        }),
        queryClient.invalidateQueries({
          queryKey: NOTIFICATION_COUNT_KEY,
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
            <span aria-live="polite" aria-label={`${unreadCount} unread notifications`}>{unreadCount}</span>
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
