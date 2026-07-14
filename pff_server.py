""" Phantom File Flinger Server for Pi and Pico W V0.3, DaveP June-July 26
    Dave Parkinson, dhparki@outlook.com
    WARNING - Demo program, insecure and potentially dangerous!
    Requires dp_sockets.py 
"""

from dp_sockets import ServerSocket
import os, sys

if sys.implementation.name == 'micropython':
    
    def isdir(dir):
        """Return True if directory exists Pico version"""
        try:
            os.stat(dir)
            return True
        except:
            return False

    def makedirs(path):     
        """Ensure dir exists Pico version, adapted from micropython mip/__init__.py"""
        split = path.split("/")

        if not split[0]:    # Handle paths starting with "/".
            split.pop(0)
            split[0] = "/" + split[0]

        if not split[-1]:   # And paths ending with "/".
            split.pop(-1)

        prefix = ""
        for i in range(len(split)):
            prefix += split[i]
            if not isdir(prefix):
                os.mkdir(prefix)
            prefix += "/"

    def rmtree(d):  
        """Remove directory and contents Pico version, adapted from micropython shutil.py"""
        for name, type, *_ in os.ilistdir(d):
            path = d + "/" + name
            if type & 0x4000:  # dir
                rmtree(path)
            else:  # file
                os.remove(path)
        os.rmdir(d)

else:
    from stat import S_ISDIR, S_ISREG, S_IMODE
    from shutil import rmtree   #type: ignore

class PFFServer(ServerSocket):
    """PFF Server socket inherits from ServerSocket"""

    def __init__(self, recv_buflen=1024, diag=0):
        super().__init__(recv_buflen, diag)
        self.add_action('dir_exists', self.dir_exists)
        self.add_action('get_dir', self.get_dir)
        self.add_action('send_file', self.send_file)
        self.add_action('del_file', self.del_file)
        self.add_action('del_dir', self.del_dir)

    if sys.implementation.name == 'micropython':
        def dir_exists(self, dir): # pyright: ignore[reportRedeclaration]
            """Return True if directory exists - Pico version"""
            return isdir(dir)        

        def get_file_info(self, entry):
            """Return file info in a relatively friendly format - Pico version"""
            fname, ftype, inode, fsize = entry
            type = 'd' if ftype & 0x4000 else '-'
            return {'type': type, 'name': fname, 'size': fsize, 'mode': 0, 'time': 0}

        def get_dir(self, dir):
            """Ensure directory exists, and return contents in a civilised format - Pico version"""
            makedirs(dir)  

            retval = []
            for entry in os.ilistdir(dir):
                retval.append(self.get_file_info(entry))
    
            return retval
    else:
        def dir_exists(self, dir):
            """Return True if directory exists - Pi version"""
            return os.path.isdir(dir)   #type: ignore

        def get_file_info(self, entry):
            """Return file info in a relatively friendly format - Pi version"""
            s = entry.stat() 
            m = s.st_mode
            type = 'd' if S_ISDIR(m) else '-' if S_ISREG(m) else '?'
            return {'type': type, 'name': entry.name, 'size': s.st_size, 'mode': S_IMODE(m), 'time':s.st_mtime}

        def get_dir(self, dir):
            """Ensure directory exists, and return contents in a civilised format - Pi version"""
            os.makedirs(dir, exist_ok=True)

            retval = []
            with os.scandir(dir) as entries:
                for entry in entries:
                    retval.append(self.get_file_info(entry))
        
            return retval

    def send_file(self, params):
        """Receive a sent file"""
        src = params['src']
        tdir = params['tdir']
        fname = tdir+'/'+src['name']
        self.wait_file(fname, src['size'])

        # Sort out file permissions and date on Pi, not Pico
        if sys.implementation.name != 'micropython':
            os.chmod(fname, src['mode'])    # Note this may not work on a non-linux file system - e.g. an exFAT USB
            os.utime(fname, (src['time'], src['time'])) # Sets target access and modified time to source modified time

        if self.diag > 1: print(f'Written file {fname}.') 

    def del_file(self, fname):
        """Delete a file"""
        os.remove(fname)
        if self.diag > 1: print(f'Deleted file {fname}.')

    def del_dir(self, dname):
        """Delete a directory and all contents"""
        rmtree(dname)
        if self.diag > 1: print(f'Deleted directory {dname} and contents.')

def main():
    print("WARNING - This insanely dangerous program allows a remote client to overwrite any directory on this machine.")
    if input("Are you sure you want to let it? (y/n): ").lower() != "y":
        return

    ss = PFFServer(diag=1)
    try:
        ip_addr = ss.ensure_wifi()
        print(f'Running PFFServer on {ip_addr} - ^C to exit')
        ss.main_loop(ip_addr)
    except KeyboardInterrupt as e:
        print('\nTerminated by keyboard interrupt.')

    print('Quitting PFFServer')

if __name__== "__main__":
    main()
