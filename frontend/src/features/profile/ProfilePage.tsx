import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { ApiError } from '../../api/ApiError'
import { getCurrentUser } from '../../api/auth_frontend'
import {
  deleteProfilePicture,
  updateUserProfile,
  uploadProfilePicture,
  type UserProfile,
} from '../../api/users'
import { useAuth } from '../../auth/useAuth'

const MAX_PROFILE_PICTURE_SIZE = 2 * 1024 * 1024

function getErrorMessage(error: unknown, fallback: string): string {
  return error instanceof ApiError ? error.message : fallback
}

export function ProfilePage() {
  const { user, updateUser } = useAuth()
  const pictureInput = useRef<HTMLInputElement>(null)
  const imageRetryUsed = useRef(false)
  const [displayName, setDisplayName] = useState(user?.display_name ?? '')
  const [jobTitle, setJobTitle] = useState(user?.job_title ?? '')
  const [bio, setBio] = useState(user?.bio ?? '')
  const [pictureFile, setPictureFile] = useState<File | null>(null)
  const [removePicture, setRemovePicture] = useState(false)
  const [isSaving, setIsSaving] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const picturePreviewUrl = useMemo(
    () => pictureFile ? URL.createObjectURL(pictureFile) : null,
    [pictureFile],
  )

  useEffect(() => () => {
    if (picturePreviewUrl) URL.revokeObjectURL(picturePreviewUrl)
  }, [picturePreviewUrl])

  if (!user) return null

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setError('')
    setSuccess('')
    setIsSaving(true)
    let pictureProfile: UserProfile | null = null

    try {
      if (pictureFile) {
        pictureProfile = await uploadProfilePicture(pictureFile)
      } else if (removePicture) {
        pictureProfile = await deleteProfilePicture()
      }

      const profile = await updateUserProfile({
        display_name: displayName.trim() || null,
        job_title: jobTitle.trim() || null,
        bio: bio.trim() || null,
      })

      updateUser(profile)
      setDisplayName(profile.display_name ?? '')
      setJobTitle(profile.job_title ?? '')
      setBio(profile.bio ?? '')
      setPictureFile(null)
      setRemovePicture(false)
      setSuccess('Your profile changes have been saved.')
    } catch (saveError) {
      if (pictureProfile) {
        // A picture operation may have succeeded before a later profile update failed.
        updateUser(pictureProfile)
        setPictureFile(null)
        setRemovePicture(false)
      }
      setError(getErrorMessage(saveError, 'Unable to save your profile changes.'))
    } finally {
      setIsSaving(false)
    }
  }

  function handleFileChange(file: File | undefined) {
    setError('')
    setSuccess('')

    if (!file) return

    if (!['image/jpeg', 'image/png'].includes(file.type)) {
      setError('Choose a JPG or PNG image.')
      return
    }

    if (file.size > MAX_PROFILE_PICTURE_SIZE) {
      setError('Choose an image smaller than 2 MB.')
      return
    }

    setPictureFile(file)
    setRemovePicture(false)
  }

  async function refreshPictureUrl() {
    if (imageRetryUsed.current) return
    imageRetryUsed.current = true

    try {
      updateUser(await getCurrentUser())
    } catch {
      // The initials fallback remains visible if the image URL cannot be refreshed.
    }
  }

  const avatarUrl = removePicture ? null : picturePreviewUrl ?? user.profile_picture_url
  const initials = (user.display_name || user.username).slice(0, 1).toUpperCase()

  return (
    <section className="work-profile">
      <div className="work-heading">
        <div>
          <h1>My Profile</h1>
          <p className="work-heading-description">Update your photo and personal information.</p>
        </div>
      </div>

      {error && <p className="work-error" role="alert">{error}</p>}
      {success && <p className="work-success" role="status">{success}</p>}

      <form className="work-panel work-profile-editor" onSubmit={(event) => void handleSubmit(event)}>
        <section className="work-profile-photo" aria-label="Profile picture">
          <div className="work-profile-picture-preview">
            {avatarUrl ? (
              <img
                src={avatarUrl}
                alt="Profile preview"
                onError={() => void refreshPictureUrl()}
                onLoad={() => { imageRetryUsed.current = false }}
              />
            ) : <span>{initials}</span>}
            <button
              className="work-profile-camera"
              type="button"
              aria-label="Choose profile picture"
              title="Choose profile picture"
              disabled={isSaving}
              onClick={() => pictureInput.current?.click()}
            >
              <svg viewBox="0 0 24 24" aria-hidden="true">
                <path d="M14 4H10L8.5 6H5a2 2 0 0 0-2 2v10a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V8a2 2 0 0 0-2-2h-3.5L14 4Z" />
                <circle cx="12" cy="13" r="3.5" />
              </svg>
            </button>
          </div>
          <input
            ref={pictureInput}
            aria-label="Choose a profile picture"
            className="work-profile-file-input"
            type="file"
            accept="image/jpeg,image/png"
            onChange={(event) => handleFileChange(event.currentTarget.files?.[0])}
          />
          <p className="work-profile-photo-help">JPG or PNG, up to 2 MB</p>
          {pictureFile && <p className="work-profile-file-name">{pictureFile.name} — preview only</p>}
          {removePicture && <p className="work-profile-file-name">Photo will be removed when saved.</p>}
          {user.profile_picture_url && !removePicture && (
            <button
              className="work-profile-remove-photo"
              type="button"
              disabled={isSaving}
              onClick={() => {
                setPictureFile(null)
                setRemovePicture(true)
                setError('')
                setSuccess('')
              }}
            >
              Remove photo
            </button>
          )}
        </section>

        <section className="work-profile-fields" aria-labelledby="profile-details-heading">
          <div>
            <h2 id="profile-details-heading">Personal information</h2>
            <p className="work-muted">These details appear on your profile. Display name is optional.</p>
          </div>
          <label>
            Display name <span className="work-field-help">Optional</span>
            <input
              autoComplete="name"
              maxLength={100}
              value={displayName}
              onChange={(event) => setDisplayName(event.currentTarget.value)}
              aria-describedby="profile-display-name-help"
              disabled={isSaving}
            />
            <span id="profile-display-name-help" className="work-field-help">Leave blank to use your username.</span>
          </label>
          <label>
            Job title <span className="work-field-help">Optional</span>
            <input
              maxLength={100}
              value={jobTitle}
              onChange={(event) => setJobTitle(event.currentTarget.value)}
              disabled={isSaving}
            />
          </label>
          <label>
            Bio <span className="work-field-help">Optional, up to 500 characters</span>
            <textarea
              maxLength={500}
              rows={4}
              value={bio}
              onChange={(event) => setBio(event.currentTarget.value)}
              disabled={isSaving}
            />
          </label>
        </section>

        <section className="work-profile-account" aria-labelledby="profile-account-heading">
          <h2 id="profile-account-heading">Account</h2>
          <dl>
            <div><dt>Username</dt><dd>{user.username}</dd></div>
            <div><dt>Email address</dt><dd>{user.email ?? 'Not set'}</dd></div>
          </dl>
        </section>

        <div className="work-profile-actions">
          <button className="work-primary" type="submit" disabled={isSaving}>
            {isSaving ? 'Saving…' : 'Save changes'}
          </button>
        </div>
      </form>
    </section>
  )
}
