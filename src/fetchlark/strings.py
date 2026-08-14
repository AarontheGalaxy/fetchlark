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
CONFIRM_CLOSE_TITLE = "Downloads in progress"
CONFIRM_CLOSE = (
    "{count} download(s) are still running. Closing now will stop them and "
    "delete their partial files. Close anyway?"
)

# --- Command line -----------------------------------------------------------

CLI_EPILOG = (
    "Addresses are handled by the yt-dlp library, which supports over a "
    "thousand sites. You are responsible for complying with the terms of "
    "service of any site you access."
)
CLI_GROUP_SELECTION = "Format selection"
CLI_GROUP_OUTPUT = "Output"
CLI_GROUP_REPORTING = "Reporting"

CLI_HELP_URLS = "One or more addresses to download. Omit to print this help."
CLI_HELP_FORMAT = "Exact format identifier to download, as listed by --list-formats."
CLI_HELP_AUDIO_ONLY = "Download the audio-only stream instead of a video stream."
CLI_HELP_MAX_HEIGHT = "Highest acceptable vertical resolution, in pixels."
CLI_HELP_DEST = "Directory to write finished files to."
CLI_HELP_TEMPLATE = "yt-dlp output template for file names."
CLI_HELP_CONCURRENCY = "How many addresses to download at the same time."
CLI_HELP_LIST_FORMATS = "List the available formats and exit without downloading."
CLI_HELP_JSON = "Print metadata as JSON and exit without downloading."
CLI_HELP_QUIET = "Suppress progress and summary output."
CLI_HELP_VERBOSE = "Write debug-level detail to the log file."

CLI_FORMAT_TABLE_HEADER = f"{'ID':<14} {'EXT':<6} {'DESCRIPTION':<28} NOTE"
CLI_FORMAT_TABLE_ROW = "{format_id:<14} {extension:<6} {label:<28} {note}"
CLI_CHOSEN_FORMAT = "Selected format: {label}"
CLI_PROGRESS = "{title}: {percent:.1f}%  {downloaded} of {total}  {rate}  ETA {eta}"
CLI_PROGRESS_UNKNOWN = "{title}: {downloaded}  {rate}"
CLI_COMPLETED = "Completed: {path}"
CLI_ERROR = "{url}: {message}"
CLI_WARN_FFMPEG_MISSING = (
    "Warning: FFmpeg was not found on PATH. Reporting works without it, but downloading does not."
)
CLI_INTERRUPTED = "Interrupted. Removed {count} partial file(s)."
CLI_INTERRUPT_STALLED = (
    "Some downloads did not stop in time and were abandoned. Any file they "
    "were still writing may be incomplete."
)
CLI_SUMMARY_FAILURES = "{count} address(es) did not complete. See the log file for details."

# --- Errors -----------------------------------------------------------------

ERR_UNSUPPORTED_URL = "That address is not supported, or is not a media page."
ERR_EXTRACTION_FAILED = "Could not read information for that address."
ERR_FORMAT_NOT_AVAILABLE = "The format '{format_id}' is not available for this item."
ERR_NO_AUDIO_ONLY_FORMAT = "This item does not offer an audio-only stream."
ERR_TEMPLATE_EMPTY = "The file name template cannot be empty."
ERR_TEMPLATE_ESCAPES = (
    "The file name template would write outside the destination folder. "
    "A template may create subfolders, but it cannot use '..' or an absolute path."
)
ERR_UNSAFE_OUTPUT_PATH = (
    "The file name for this item would fall outside the destination folder, "
    "so nothing was downloaded."
)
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
