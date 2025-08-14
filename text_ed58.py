# imports
import re
import sys
import time
import termios
import struct
import fcntl
import copy
import errno

from raw_mode import die
from text_ed import Renderer

# Constants

EDITOR_VERSION = "0.0.1"
PAGE_UP = 'PAGE_UP'
PAGE_DOWN = 'PAGE_DOWN'
HOME_KEY = 'HOME_KEY'
END_KEY = 'END_KEY'
DELETE = 'DELETE'

CTRL_KEY = lambda k: ord(k) & 0x1F


class ERow:
    def __init__(self, chars=""):
        self.chars = chars
        self.size = len(chars)


# terminal
class Terminal:
    """
    Handles terminal related operations
    """

    def __init__(self):
        self.orig_termios = None
        self.fd = sys.stdin.fileno()

    def die(self, message):
        """
        Prints an error message and exits the program.
        """
        print(f"Error: {message}", file=sys.stderr)
        self.disable_raw_mode()
        sys.exit(1)

    def disable_raw_mode(self):
        """
        Restores the original terminal settings stored in global
        """
        try:
            if self.orig_termios:
                termios.tcsetattr(self.fd, termios.TCSAFLUSH, self.orig_termios)
        except termios.error as e:
            die(f"Failed to restore terminal settings: {e}")

    def enable_raw_mode(self):
        """
        Enable raw mode by turning off flags
        """
        try:
            self.orig_termios = termios.tcgetattr(self.fd)
            raw = copy.deepcopy(self.orig_termios)  # Get current terminal attributes
            raw[0] &= ~(termios.BRKINT | termios.ICRNL | termios.INPCK | termios.ISTRIP | termios.IXON)
            raw[1] &= ~termios.OPOST
            raw[2] |= termios.CS8
            raw[3] &= ~(termios.ECHO | termios.ICANON | termios.IEXTEN | termios.ISIG)

            VMIN = termios.VMIN
            VTIME = termios.VTIME
            raw[6][VMIN] = 1
            raw[6][VTIME] = 0
            termios.tcsetattr(self.fd, termios.TCSAFLUSH, raw)
        except termios.error as e:
            die(f"Failed to set terminal to raw mode: {e}")

    def editor_read_key(self):
        """
        Read a single keypress from stdin.
        """
        try:
            c = sys.stdin.read(1)
            if c == '\x1b':
                seq = sys.stdin.read(1)
                if seq == '[':
                    second_seq = sys.stdin.read(1)
                    if second_seq == '1' or second_seq == '7':
                        if sys.stdin.read(1) == '~':
                            return HOME_KEY
                    elif second_seq == '3':
                        if sys.stdin.read(1) == '~':
                            return DELETE
                    elif second_seq == '4' or second_seq == '8':
                        if sys.stdin.read(1) == '~':
                            return END_KEY
                    elif second_seq == '5':
                        if sys.stdin.read(1) == '~':
                            return PAGE_UP
                    elif second_seq == '6':
                        if sys.stdin.read(1) == '~':
                            return PAGE_DOWN
                    elif second_seq == 'A':
                        return 'ARROW_UP'
                    elif second_seq == 'B':
                        return 'ARROW_DOWN'
                    elif second_seq == 'C':
                        return 'ARROW_RIGHT'
                    elif second_seq == 'D':
                        return 'ARROW_LEFT'
                    elif second_seq == 'H':
                        return HOME_KEY
                    elif second_seq == 'F':
                        return END_KEY
                elif seq == 'O':
                    second_seq = sys.stdin.read(1)
                    if second_seq == 'H':
                        return HOME_KEY
                    elif second_seq == 'F':
                        return END_KEY
                return None
            if not c:
                self.die("Read Failed")
            return ord(c)
        except IOError as e:
            if e.errno == errno.EAGAIN:
                self.die("Non Blocking read returned no data.")
        except Exception as e:
            self.die(f"Unexpected error occured: {e}")

    def getWindowSize(self):
        """
        Get current window size
        :return: No of rows, No of Cols in the window
        """
        try:
            ws = struct.unpack('hh',
                               fcntl.ioctl(self.fd, termios.TIOCGWINSZ,
                                           struct.pack('hh', 0, 0)))
            rows, cols = ws
            if rows > 0 and cols > 0:
                return rows, cols
        except Exception as e:
            self.die(f"Unexpected error occurred: {e}")  # Fall back to cursor position method if ioctl fails


# File i/o

class FileIO:
    def __init__(self, renderer):
        self.renderer = renderer

    def open_file(self, filename):
        """ Open a file and load its contents into the editor"""
        try:
            with open(filename, 'r') as file:
                lines = file.readlines()
                for line in lines:
                    self.renderer.row.append(ERow(line.rstrip('\n')))
                self.renderer.numrows = len(self.renderer.row)
        except Exception as e:
            print(f"Error opening file: {e}")


# append buffer

class AppendBuffer:
    def __init__(self):
        self.buf = []
        self.length = 0

    def append(self, s):
        self.buf.append(s)
        self.length += len(s)

    def free(self):
        self.buf = []
        self.length = 0

    def __str__(self):
        return ''.join(self.buf)


# output
class Cursor:
    def __init__(self, rows, cols):
        self.cx = 0
        self.cy = 0
        self.rows = rows
        self.cols = cols

    # Cursor movement definitions
    def move_left(self):
        if self.cx > 0:
            self.cx -= 1

    def move_right(self):
        if self.cx < self.cols - 1:
            self.cx += 1

    def move_up(self):
        if self.cy > 0:
            self.cy -= 1

    def move_down(self):
        if self.cy < self.rows - 1:
            self.cy += 1

    def home_key(self):
        self.cx = 0

    def end_key(self):
        self.cx = self.cols - 1

# Syntax highlighting colors (ANSI escape codes)
HL_NORMAL = "\033[0m"
HL_KEYWORD = "\033[1;34m"
HL_DATATYPE = "\033[1;32m"
HL_COMMENT = "\033[1;90m"
HL_STRING = "\033[1;33m"
HL_NUMBER = "\033[1;35m"
HL_PREPROCESSOR = "\033[1;36m"

C_KEYWORDS = {"if", "else", "for", "while", "return", "switch", "case", "break", "continue"}
C_DATATYPES = {"int", "char", "float", "double", "void", "struct", "long", "short"}

class ERow:
    def __init__(self, chars=""):
        self.chars = chars
        self.size = len(chars)
        self.highlight = []  # Store syntax highlighting info
        self.update_highlight()
    
    def update_highlight(self):
        self.highlight = [HL_NORMAL] * self.size
        tokens = re.findall(r'\b\w+\b|\".*?\"|\/\/.*|\/\*.*?\*\/|\d+', self.chars)
        index = 0
        for token in tokens:
            start = self.chars.find(token, index)
            end = start + len(token)
            if token in C_KEYWORDS:
                self.highlight[start:end] = [HL_KEYWORD] * len(token)
            elif token in C_DATATYPES:
                self.highlight[start:end] = [HL_DATATYPE] * len(token)
            elif token.startswith("//") or token.startswith("/*"):
                self.highlight[start:end] = [HL_COMMENT] * len(token)
            elif token.startswith("\"") and token.endswith("\""):
                self.highlight[start:end] = [HL_STRING] * len(token)
            elif re.match(r'^[0-9]+$', token):
                self.highlight[start:end] = [HL_NUMBER] * len(token)
            elif token.startswith("#"):
                self.highlight[start:end] = [HL_PREPROCESSOR] * len(token)
            index = end

# Renderer
class Renderer:
    """
    Handles the rendering of the editor screen
    """

    def __init__(self, rows=0, cols=0):
        self.terminal = Terminal()
        self.rows, self.cols = self.terminal.getWindowSize()
        self.ab = AppendBuffer()
        self.cursor = Cursor(self.rows, self.cols, self)
        self.numrows = 0
        self.row = []  # List to store ERow objects
        # Vertical scrolling
        self.rowoff = 0  # Row offset

    def editor_scroll(self):
        if self.cursor.cy < self.rowoff:
            self.rowoff = self.cursor.cy
        if self.cursor.cy >= self.rowoff + self.rows:
            self.rowoff = self.cursor.cy - self.rows + 1

    def editor_draw_rows(self):
        for y in range(self.rows):
            filerow = y + self.rowoff
            if filerow < self.numrows:
                row = self.row[filerow].chars
                self.ab.append(row[:self.cols])  # Trim text to screen width
            else:
                if y == self.rows // 3 and self.numrows == 0:
                    welcome = f"Text editor -- version {EDITOR_VERSION}"
                    padding = (self.cols - len(welcome)) // 2
                    if padding:
                        self.ab.append("~")
                        padding -= 1

                    while padding:
                        self.ab.append(" ")
                        padding -= 1

                    self.ab.append(welcome)
                else:
                    self.ab.append("~")
            self.ab.append("\x1b[K")

            if y < self.rows - 1:
                self.ab.append("\r\n")

    def editor_refresh_screen(self):
        self.editor_scroll()
        self.ab.free()
        self.ab.append("\x1b[H")

        self.editor_draw_rows()

        self.ab.append(f"\x1b[{(self.cursor.cy - self.rowoff) + 1};{self.cursor.cx + 1}H")
        self.ab.append("\x1b[?25h")

        sys.stdout.write(self.ab.__str__())
        sys.stdout.flush()
        self.ab.free()
        
# input
class KeyProcessor:
    """
    Handles key presses and maps them to the corresponding actions
    """

    def __init__(self, editor):
        """
        Initializes the key processor with a reference to the editor instead
        :type editor: object
        :param editor: The editor instance to interact with
        """
        self.editor = editor
        self.keymap = {
            CTRL_KEY('q'): self.quit_editor,
            'ARROW_UP': self.editor.render.cursor.move_up,
            'ARROW_DOWN': self.editor.render.cursor.move_down,
            'ARROW_LEFT': self.editor.render.cursor.move_left,
            'ARROW_RIGHT': self.editor.render.cursor.move_right,
            HOME_KEY: self.editor.render.cursor.home_key,
            END_KEY: self.editor.render.cursor.end_key,
            PAGE_UP: self.page_up,
            PAGE_DOWN: self.page_down,
        }

    def editor_process_keypress(self, key):
        """
        Processes a keypress and executes the associated action with which it is mapped.
        """
        action = self.keymap.get(key, self.default_action)
        action()

    def add_keybinding(self, key, action):
        """
        Adds a new keybinding to the keymap
        :param key: The ASCII value of the key to bind.
        :param action: The function to execute for this key.
        """
        self.keymap[key] = action

    def quit_editor(self):
        """
        Quits the editor, restoring the terminal state and exiting.
        """
        sys.stdout.write("\x1b[2J")
        sys.stdout.write("\x1b[H")
        sys.stdout.flush()
        self.editor.terminal.disable_raw_mode()
        sys.exit(0)

    def page_up(self):
        times = self.editor.render.rows
        while times > 0:
            self.editor.render.cursor.move_up()
            times -= 1

    def page_down(self):
        times = self.editor.render.rows
        while times > 0:
            self.editor.render.cursor.move_down()
            times -= 1

    def default_action(self):
        """
        Default action for unmapped keys.
        """
        pass


class Editor:
    def __init__(self):
        self.terminal = Terminal()
        self.render = Renderer()
        self.render.init_rows()  # Initialize rows
        self.key_processor = KeyProcessor(self)
        self.file_io = FileIO(self.render)

    # init

    def run(self):
        try:
            self.terminal.enable_raw_mode()
            while True:
                self.render.editor_refresh_screen()
                key = self.terminal.editor_read_key()
                self.key_processor.editor_process_keypress(key)
        finally:
            self.terminal.disable_raw_mode()


if __name__ == "__main__":
    text_editor = Editor()
    text_editor.run()
