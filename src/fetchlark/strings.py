"""Central catalogue of user-facing strings.

Every string shown to a user -- window titles, button labels, column headers,
error messages, command-line help -- lives here so that the application can be
translated later without hunting through the code base. Modules import the
constants; they never inline literals of their own.
"""

from __future__ import annotations

# --- Application identity ---------------------------------------------------

APP_NAME = "Fetchlark"
APP_TAGLINE = "A front end for the yt-dlp media library."

# --- Media and format descriptions ------------------------------------------

FORMAT_AUDIO_ONLY = "Audio only"
FORMAT_RESOLUTION = "{height}p"
FORMAT_UNKNOWN_RESOLUTION = "Unknown resolution"
FORMAT_SIZE_SUFFIX = " ({size})"
SIZE_UNKNOWN = "size unknown"
DURATION_UNKNOWN = "Unknown duration"
RATE_TEMPLATE = "{size}/s"
RATE_UNKNOWN = "--"
ETA_UNKNOWN = "--"
UPLOADER_UNKNOWN = "Unknown uploader"
TITLE_UNKNOWN = "Untitled"

# --- Interface labels -------------------------------------------------------

URL_PLACEHOLDER = "Paste an address, for example https://example.com/watch?v=PLACEHOLDER"
BUTTON_FETCH = "Fetch details"
BUTTON_ADD_TO_QUEUE = "Add to queue"
BUTTON_CANCEL = "Cancel"
BUTTON_PAUSE = "Pause"
BUTTON_RESUME = "Resume"
BUTTON_CHOOSE_FOLDER = "Choose folder…"
LABEL_FORMAT = "Format"
LABEL_DESTINATION = "Destination"
LABEL_TEMPLATE = "File name template"
LABEL_CONCURRENCY = "Simultaneous downloads"
LABEL_VERBOSE_LOGGING = "Write debug detail to the log file"
DIALOG_SETTINGS_TITLE = "Settings"
DIALOG_CHOOSE_FOLDER_TITLE = "Choose a destination folder"
BUTTON_SETTINGS = "Settings…"
LABEL_NO_MEDIA = "No item loaded."
LABEL_MEDIA_SUMMARY = "{title} — {uploader} — {duration}"

COLUMN_TITLE = "Title"
COLUMN_FORMAT = "Format"
COLUMN_STATE = "State"
COLUMN_PROGRESS = "Progress"
COLUMN_RATE = "Rate"
COLUMN_ETA = "Remaining"
COLUMN_SIZE = "Size"

STATE_LABELS = {
    "queued": "Queued",
    "extracting": "Reading details",
    "downloading": "Downloading",
    "postprocessing": "Processing",
    "paused": "Paused",
    "completed": "Completed",
    "cancelled": "Cancelled",
    "failed": "Failed",
}

STATUS_FETCHING = "Reading details for {url}"
STATUS_READY = "Ready."
STATUS_QUEUED = "Added {title} to the queue."
STATUS_SETTINGS_SAVED = "Settings saved."

# --- Errors -----------------------------------------------------------------

ERR_UNSUPPORTED_URL = "That address is not supported, or is not a media page."
ERR_EXTRACTION_FAILED = "Could not read information for that address."
ERR_FORMAT_NOT_AVAILABLE = "The format '{format_id}' is not available for this item."
ERR_NO_AUDIO_ONLY_FORMAT = "This item does not offer an audio-only stream."
ERR_TEMPLATE_EMPTY = "The file name template cannot be empty."
ERR_DOWNLOAD_FAILED = "The download did not finish. See the log file for details."
ERR_NETWORK = "The network request failed. Check your connection and try again."
ERR_DISK_FULL = "There is not enough free space on the destination drive."
ERR_FFMPEG_MISSING = (
    "FFmpeg was not found on PATH. Install it and restart the application; "
    "see the Requirements section of the README."
)
ERR_UNEXPECTED = "An unexpected error occurred. See the log file for details."

# --- Logging ----------------------------------------------------------------

LOG_STARTUP = "%s %s starting"
LOG_FFMPEG_FOUND = "FFmpeg found at %s"
