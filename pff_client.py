""" Phantom File Flinger Client for Raspberry Pi V0.3, DaveP June-July 26 
    Dave Parkinson, dhparki@outlook.com
    WARNING - Demo program, insecure and potentially dangerous!
    Requires dp_sockets.py and our_utils.py 
"""

import sys

if sys.implementation.name == 'micropython':
    print('Sorry, client program needs a GUI, so for Pi only!')
    sys.exit()

import os, stat, re, json
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout, QScrollArea,
                             QPushButton, QLabel, QLineEdit, QFileDialog, QMessageBox )
from PyQt5.QtCore import QRegularExpression
from PyQt5.QtGui import QFont, QRegularExpressionValidator
from our_utils import stfu
from time import time
from dp_sockets import ClientSocket, ServerError, DisconnectionError

START_WIDTH = 1000
START_HEIGHT = 500

class OurSettings():
    """Our simple settings class"""    
    def __init__(self, defaults, fname=''):
        self._fname = fname if fname else os.path.dirname(__file__)+'/settings.json'
        try:
            with open(self._fname, "r") as f: 
                self._settings = json.load(f)
        except:
            self._settings = defaults

    def get_settings(self):
        """Return a copy of current settings"""
        return self._settings.copy()
    
    def put_settings(self, settings):
        """Update settings and write back if necessary"""
        if settings != self._settings:
            self._settings = settings.copy()
            with open(self._fname, "w") as f:
                json.dump(self._settings, f)

class PFFMainWindow(QMainWindow):

    def __init__(self):
        """PFFMainWindow constructor"""
        super().__init__()
        self.resize(START_WIDTH, START_HEIGHT)
        self.setWindowTitle("Phantom File Flinger")
        self.setup_ui()
        self.copy_in_progress = False
        self.copy_cancelled = False

    def closeEvent(self, event):
        """Special processing on close"""
        if self.copy_in_progress:
            QMessageBox.critical(self, "Copy in progress", "Please cancel before qutting!")
            event.ignore()
        else:
            event.accept()
        
    def setup_ui(self):
        """Setup the user interface"""
        self.oursettings = OurSettings({'ip_address': '127.0.0.1', 
                                        'source_path': '', 
                                        'target_path': ''})
        settings = self.oursettings.get_settings()

        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        main_layout = QVBoxLayout(central_widget)
        
        # Title label
        title_label = QLabel("Phantom File Flinger Client")
        title_font = QFont()
        title_font.setPointSize(14)
        title_font.setBold(True)
        title_label.setFont(title_font)
        main_layout.addWidget(title_label)
        
        grid_layout = QGridLayout()

        # Server address
        grid_layout.addWidget(QLabel('Server IP address:'), 0, 0)
        self.ip_address = QLineEdit(settings['ip_address'])
        self.ip_address.setValidator(QRegularExpressionValidator(QRegularExpression(r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}')))
        grid_layout.addWidget(self.ip_address, 0, 1)

        # Source path
        grid_layout.addWidget(QLabel('Source Path:'), 2, 0)
        self.source_path = QLineEdit(settings['source_path'])
        self.source_path.setPlaceholderText("Source path on this machine")
        grid_layout.addWidget(self.source_path, 2, 1)

        self.browse_button = QPushButton("Browse")
        self.browse_button.clicked.connect(self.browse_clicked)   
        grid_layout.addWidget(self.browse_button, 2, 2)

        # Target path
        grid_layout.addWidget(QLabel('Target Path:'), 3, 0)
        self.target_path = QLineEdit(settings['target_path'])
        self.target_path.setPlaceholderText("Target path on remote machine")
        grid_layout.addWidget(self.target_path, 3, 1)

        self.duplicate_button = QPushButton("Duplicate")
        self.duplicate_button.clicked.connect(self.duplicate_clicked)   
        grid_layout.addWidget(self.duplicate_button, 3, 2)

        main_layout.addLayout(grid_layout)

        # Text scroll box        
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)

        self.progress_label = QLabel("Copy progress...")
        self.progress_label.setWordWrap(True)

        scroll_widget = QWidget()                 
        scroll_vbox = QVBoxLayout()              
        scroll_vbox.addWidget(self.progress_label)
        scroll_vbox.addStretch()    # Gap below starting text
        scroll_widget.setLayout(scroll_vbox)
        self.scroll_area.setWidget(scroll_widget)

        main_layout.addWidget(self.scroll_area)

        # Control buttons layout
        buttons_layout = QHBoxLayout()
        
        # Play/Pause button
        self.copy_button = QPushButton("Copy")
        self.copy_button.clicked.connect(self.copy_clicked)
        buttons_layout.addWidget(self.copy_button)
        
        # Cancel button
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.cancel_clicked)
        self.cancel_button.setEnabled(False)

        buttons_layout.addWidget(self.cancel_button)
        
        main_layout.addLayout(buttons_layout)

    @stfu   # suppress libpng warning: iCCP: known incorrect sRGB profile
    def get_directory_path(self):
        """Get directory path from user"""
        dir_path = QFileDialog.getExistingDirectory(
            self,
            "Open a folder",
            None,   #os.path.expanduser("~"),
            QFileDialog.ShowDirsOnly
        )
        return dir_path

    def browse_clicked(self):
        """Browse for directory on local machine"""
        if path := self.get_directory_path():
            self.source_path.setText(path)

    def duplicate_clicked(self):
        """Set remote path to same as source path"""
        self.target_path.setText(self.source_path.text())

    def enable_gui(self, enabled):
        """Enable/disable gui to reflect busy status"""
        self.ip_address.setEnabled(enabled)
        self.source_path.setEnabled(enabled)
        self.browse_button.setEnabled(enabled)
        self.target_path.setEnabled(enabled)
        self.duplicate_button.setEnabled(enabled)
        self.copy_button.setEnabled(enabled)
        self.cancel_button.setEnabled(not enabled)

    def copy_clicked(self):
        """Perform copy"""
        self.copy_cancelled = False

        ip_addr = self.ip_address.text()
        source_root = self.source_path.text()
        target_root = self.target_path.text()

        if not os.path.isdir(source_root):
            self.show_error(f"Source directory {source_root} not found on this machine.")
            return

        if not re.search("^(/[a-zA-Z0-9_. -]+)+/?$", target_root):
            self.show_error(f"Target {target_root} does not appear to be a valid full path.")
            return

        # This seems like a good point to save settigns
        self.oursettings.put_settings({'ip_address': ip_addr, 
                                       'source_path': source_root, 
                                       'target_path': target_root})

        self.client = ClientSocket(diag=0)

        try:
            self.client.connect(ip_addr)

            if not self.client.do_action('dir_exists', target_root):
                if not self.okay_cancel(f"Target directory {target_root} not found on remote machine - do you want to create it?"):
                    return

            self.copy_in_progress = True
            self.enable_gui(False)
            start_time = time()
            self.process_dir(source_root, target_root)
            self.show_progress(f"Copy complete in {int(time()-start_time)} seconds.")
            QApplication.processEvents()   
            self.scroll_progress()

        except ConnectionRefusedError:
            self.show_error(f'Connection refused - is the PFF server running on {ip_addr}?')
        except ServerError as e:
            self.show_error(f'Server Error: {e}')
        except DisconnectionError as e:
            self.show_error(f'Disconnection error: {e}')
        except RuntimeError as e:
            self.show_error(f'Runtime error: {e}')
        finally:
            self.client.disconnect()
            self.copy_in_progress = False
            self.enable_gui(True)

    def show_error(self, msg):
        """Give an error message"""
        QMessageBox.critical(self, "Copy failed", msg)

    def okay_cancel(self, msg):
        """Ask an okay/cancel question (treats escape as cancel)"""
        retval = QMessageBox.question(self, "Continue?", msg, 
                                      QMessageBox.StandardButton.Ok | QMessageBox.StandardButton.Cancel)
        return retval==QMessageBox.StandardButton.Ok

    def get_file_info(self, entry):
        """Return file info in a relatively friendly format"""
        s = entry.stat() 
        m = s.st_mode
        type = 'd' if stat.S_ISDIR(m) else '-' if stat.S_ISREG(m) else '?'
        return {'type': type, 'name': entry.name, 'size': s.st_size, 'mode': stat.S_IMODE(m), 'time':s.st_mtime}

    def process_dir(self, sdir, tdir, depth=0):
        """Process directory - called recursively"""
        self.show_progress(f"{'    '*depth}Scanning {sdir}")

        target_entries = self.client.do_action('get_dir', tdir)   

        with os.scandir(sdir) as entries:
            for entry in entries:
                src = self.get_file_info(entry)
                targ = next((t for t in target_entries if t['name'] == src['name']), None)

                if src['type'] == '-':
                    if targ and targ['type'] != '-':
                        raise RuntimeError('Target type mis-match')
                    
                    # Note - targ['time'] will be zero for Pico, so always overwrite.
                    if not targ or src['time'] > targ['time']:  # TODO Consider possible clock difference?
                        self.show_progress(f"{'    '*depth}Copying {src['name']}")
                        self.client.start_action('send_file', {'src': src, 'tdir': tdir})
                        self.client.send_file(sdir+'/'+src['name'], src['size'])  # We send the file contents immediately following the command                     
                        self.client.end_action() 

                QApplication.processEvents()    # A bit kludgy - but will force a QT update and check for cancel button
                self.scroll_progress()
                if self.copy_cancelled:
                    raise RuntimeError('Cancelled by user')

                if src['type'] == 'd':
                    self.process_dir(sdir+'/'+entry.name, tdir+'/'+entry.name, depth+1)

                if targ:
                    target_entries.remove(targ) # Entry processed - remove from target list

            # Finally, remove any target files or directories left over            
            for t in target_entries:
                if t['type'] == '-':
                    self.show_progress(f"{'    '*depth}Deleting file {t['name']}")
                    self.client.do_action('del_file', tdir+'/'+t['name'])   
                elif t['type'] == 'd':
                    self.show_progress(f"{'    '*depth}Deleting directory {t['name']}")
                    self.client.do_action('del_dir', tdir+'/'+t['name'])   

                QApplication.processEvents()    # Again, a bit kludgy!
                self.scroll_progress()
                if self.copy_cancelled:
                    raise RuntimeError('Cancelled by user')
 
    def show_progress(self, s):
        """Add text to progress box"""
        self.progress_label.setText(self.progress_label.text()+'\n'+s)

    def scroll_progress(self):
        """Scroll progress box to end - call after a QT update"""
        self.scroll_area.verticalScrollBar().setValue(self.scroll_area.verticalScrollBar().maximum())

    def cancel_clicked(self):
        """Cancel copy"""
        self.copy_cancelled = True

# Main function to run the application
def main():
    app = QApplication([])
    window = PFFMainWindow()
    window.show()
    app.exec_()

if __name__ == "__main__":
    main()
