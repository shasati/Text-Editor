# imports
import sys
import tty
import termios
import copy
import errno


# Definitions


def iscntrl(char):
    return ord(char) < 32 or ord(char) == 127


def ctrl_key(k):
    """
    Simulates the CTRL_KEY macro in C by applying a bitwise AND with 0x1F. This gives the control character
    equivalent of the given character

    :param k: Character to process
    :return: The control character's ASCII value.
    """
    return ord(k) & 0x1F


# data


try:
    fd = sys.stdin.fileno()
    original_termios = termios.tcgetattr(fd)
except termios.error as e:
    print(f"Failed to set terminal attributes: {e}")


# terminal

def die(message):
    """
    Prints an error message and exits the program.
    """
    print(f"Error: {message}", file=sys.stderr)
    sys.exit(1)


def disable_raw_mode():
    """
    Disables raw mode for the terminal
    :return:
    """
    try:
        termios.tcsetattr(fd, termios.TCSAFLUSH, original_termios)
    except termios.error as e:
        die(f"Failed to restore terminal settings: {e}")


def enable_raw_mode():
    """
    Enable raw mode by turning of flags
    """
    try:
        raw = copy.deepcopy(original_termios)  # Get current terminal attributes
        raw[0] &= ~(termios.BRKINT | termios.ICRNL | termios.INPCK | termios.ISTRIP | termios.IXON)
        raw[1] &= ~termios.OPOST
        raw[2] |= termios.CS8
        raw[3] &= ~(termios.ECHO | termios.ICANON | termios.IEXTEN | termios.ISIG)

        VMIN = termios.VMIN
        VTIME = termios.VTIME
        raw[6][VMIN] = 1
        raw[6][VTIME] = 0
        termios.tcsetattr(fd, termios.TCSAFLUSH, raw)
    except termios.error as e:
        die(f"Failed to set terminal to raw mode: {e}")


def editor_read_key():
    try:
        c = sys.stdin.read(1)
        if not c:
            die("Read Failed")
        return ord(c)
    except IOError as e:
        if e.errno == errno.EAGAIN:
            die("Non Blocking read returned no data.")
    except Exception as e:
        die(f"Unexpected error occured: {e}")


# input

def editor_process_keypress():
    c = editor_read_key()

    switch_dict = {
        ctrl_key('q'): lambda: sys.exit(0)
    }

    if c in switch_dict:
        switch_dict[c]()
    else:
        pass


# init

if __name__ == "__main__":
    try:
        enable_raw_mode()
        while True:
            editor_process_keypress()
    finally:
        disable_raw_mode()
