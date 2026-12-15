""" Simple sockets V0.5 for Pi or Pico W, DaveP June-Nov 26
    V0.3 First GitHub release July 26
    V0.4 Added available networks Oct 26
    V0.5 Added asynch option and optional cleanup Nov 26
    Mostly by Dave Parkinson, dhparki@outlook.com
    See inline credits for various borrowings
"""

import sys, socket, json
from time import sleep
        
class DisconnectionError(Exception):
    """Special error for unexpeced disconnection"""
    pass

class ServerError(Exception):
    """General purpose error for something gone wrong on the server"""
    pass

class DPSocket():
    """Class giving base behaviour for sockets - client and server sockets derive from this."""

    def __init__(self, recv_buflen=1024, diag=0):
        """ DPSocket constructor

        Parameters
            recv_buflen (int, optional) - Receive buffer length, default 1024
            diag (int, optional)        - How much diagnostic information to give.
                                          0=none, 1=brief, 2=informative, 3=verbose (default 0)
        """
        self.connection = None          # Socket we're using for send/receive
        self.diag = diag
        self.recv_buflen = recv_buflen  # For calls to socket recv
        self.data_buffer = bytearray()  # Need to buffer incoming bytes

    def cleanup(self):
        """ DPSocket optional cleanup """
        self.disconnect()

    def ensure_wifi(self):
        """Ensure WiFi connection on Pico, or any network on Pi

        Returns
            ip_addr (str)           - The IPv4 address for the network, e.g. 192.168.0.1

        """
        if sys.implementation.name == 'micropython':
            # Simple Pico wifi connection.  See https://github.com/monkmakes/mm_wlan for a smarter alternative.

            import network # type: ignore
            from time import sleep

            def get_ip_addr(wlan):  # Return ip address or '' if not connected
                return wlan.ifconfig()[0] if wlan.status() == network.STAT_GOT_IP else ''
            
            def signal_strength(rssi):  # Text description of signal strength
                return "excellent" if rssi > -50 else "good" if rssi > -60 else "fair" if rssi > -70 else "weak" if rssi > -80 else "terrible"

            wlan = network.WLAN(network.STA_IF)
            wlan.active(True)
            wlan.config(pm = 0xa11140)  # Disable Pico power-save

            if not (ip := get_ip_addr(wlan)):
                print('Connect to WiFi:')
                while not ip:
                    ssid = input('Network name (ssid): ')
                    password = input('Password: ')
                    print(f'Connecting to {ssid}...', end='')
                    wlan.connect(ssid, password)
                    while not (ip := get_ip_addr(wlan)):
                        if wlan.status() in {network.STAT_WRONG_PASSWORD, network.STAT_NO_AP_FOUND, network.STAT_CONNECT_FAIL}:
                            print('\nConnection failed - check ssid and password.  Try again, or ^C to quit.')
                            print('Available networks:',end=' ')
                            for s in wlan.scan():
                                print(s[0].decode('utf-8'), end=' ')
                            print()
                            break
                        sleep(1)
                        print('.', end='')
                rssi = int(wlan.status("rssi"))
                print(f'\nConnected with signal strength = {rssi} ({signal_strength(rssi)})')
            return ip
        else:
            # If not on Pico, just get local IP address (might not be wifi, but no problem)
            # From https://stackoverflow.com/questions/60656088/how-to-get-wireless-lan-adapter-wi-fi-ip-address-in-python"""
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                s.connect(('10.255.255.255', 1))    # doesn't have to be reachable
                ip = s.getsockname()[0]             # type: ignore
            except:
                ip = '127.0.0.1'                    # localhost
            finally:
                s.close()
            return ip

    def connect(self):
        raise NotImplementedError() # Requires override

    def disconnect(self):
        """Disconnect any current socket connection"""
        if self.connection:
            self.connection.close()
            self.connection = None
            if self.diag > 0: print('Connection closed')

    def wait_string(self, maxlen = 0):
        """Wait for a utf-8 string, with a zero delimiter
        
        Parameters
            maxlen (int, optional)  - the maximum length of string to wait for
                                      default 0 means unlimited
        
        Returns
            string (str)            - the string received

        Raises
            RuntimeError, DisconnectionError
        """
        if not self.connection:
            RuntimeError('Not connected')
        
        # IMPORTANT - If the client sends 'Hello\0' then 'World\0' we may receive 'Hel' then 'lo\0World\0', or whatever.
        # So we have to buffer and search for delimiters.  (An amazing amount of sample code fails to take account of this!)
        while True:
            index = self.data_buffer.find(b'\0')    # Need to do this first, in case previous string left in buffer
            if index != -1:
                retval = self.data_buffer[:index].decode('utf-8')
                self.data_buffer = self.data_buffer[index+1:]
                if self.diag > 2: print(f'Re1ceived {retval}')
                return retval

            data = self.connection.recv(self.recv_buflen)  # type: ignore
            if not data:
                raise DisconnectionError('Unexpected disconnection')   # Is this the best thing to do here?

            if maxlen and len(self.data_buffer) + len(data) > maxlen:
                raise RuntimeError(f'String exceeded {maxlen} bytes')

            self.data_buffer += data

    def wait_bytes(self, data_length):
        """Wait for a specified amount of binary data

        Parameters
            data_length (int)   - how many bytes to wait for
        
        Returns
            bytes (bytes)       - the data received

        Raises
            RuntimeError, DisconnectionError
        """
        if not self.connection:
            raise RuntimeError('Not connected')
        
        while True:
            if len(self.data_buffer) >= data_length:    # Need to do this first, in case bytes left in buffer
                retval = self.data_buffer[:data_length]
                self.data_buffer = self.data_buffer[data_length:] 
                return retval

            data = self.connection.recv(self.recv_buflen)
            if not data:
                raise DisconnectionError('Unexpected disconnection')

            self.data_buffer += data

    def wait_file(self, fname, data_length, buflen = 1024):
        """Wait for a specified amount of binary data and write to a file
        
        Parameters
            fname (str)             - the filename to write (full path recommended)
            data_length (int)       - the length of the file to wait for
            buflen (int, optional)  - the buffer length for file output, default 1024
            
        """
        with open(fname, mode='wb') as file:
            bytes_left = data_length
            while bytes_left:
                bytes_to_write = min(bytes_left, buflen)
                file.write(self.wait_bytes(bytes_to_write))
                bytes_left -= bytes_to_write

    def send_string(self, string):
        """Send a utf-8 string followed by a zero delimiter

        Parameters
            string (str)            - the string to send
                
        """
        if self.diag > 2: print(f'Sending {string}')
        self.send_bytes(string.encode('utf-8')+b'\0')  

    def send_bytes(self, bytes):
        """Send a byte stream

        Parameters
            bytes (bytes)           - the bytes to send
        
        Raises
            RuntimeError
        
        """
        if not self.connection:
            raise RuntimeError('Not connected')

        if sys.implementation.name != 'micropython':
            self.connection.sendall(bytes)  #Nice and simple, but...
        else:
            # https://docs.micropython.org/en/latest/library/socket.html
            # The behaviour of this method on non-blocking sockets is undefined. Due to this, on MicroPython, 
            # it's recommended to use write() method instead, which has the same “no short writes” policy for 
            # blocking sockets, and will return number of bytes sent on non-blocking sockets.

            written = 0     # Hopefully this works on blocking and non-blocking!
            while written < len(bytes):
                written += self.connection.write(bytes[written:])

    def send_file(self, fname, size=-1, bufsize=1024):
        """Send a file

        Parameters
            fname (str)             - the filename to send (full path recommended)
            size (int, optional)    - the length of the file if known - for sanity checking
            bufsize (int, optional) - the buffer length for file input, default 1024
        
        Raises
            RuntimeError
        """
        if self.diag > 1: print(f'Sending {fname}, length {size}')
        bytes_sent = 0
        with open(fname, 'rb') as file:
            while True:
                chunk = file.read(bufsize)
                if not chunk:
                    break
                self.send_bytes(chunk)
                bytes_sent += len(chunk)
        if size >= 0 and bytes_sent != size:    # Sanity check!
            raise RuntimeError(f'Send mismatch - bytes_sent = {bytes_sent}, len={len}')

class ServerSocket(DPSocket):
    """Server socket inherits from DPSocket"""

    def __init__(self, recv_buflen=1024, diag=0):
        """ ServerSocket constructor

        Parameters
            recv_buflen (int, optional) - Receive buffer length, default 1024
            diag (int, optional)        - How much diagnostic information to give.
                                          0=none, 1=brief, 2=informative, 3=verbose (default 0)
        """
        super().__init__(recv_buflen, diag)
        self.action_list = []

    def connect(self, ip_addr, port=42424):
        """As a server, listen for a client socket conenction on a given port - only one allowed ATM
        
        Parameters
            ip_addr (str)   - The IPv4 address for the network, e.g. 127.0.0.1 for localhost
            port (int, opt) - The Tcp/ip port number to use, default 42424

        """
        if self.connection:
            self.disconnect()
            if self.diag > 0: print('Only one server connection allowed - previous one closed')

        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM) # This socket is used to listen for connections

        #Use this is we start getting 'OSError: [Errno 98] EADDRINUSE'
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

        server.bind(socket.getaddrinfo(ip_addr, port)[0][-1])
        if self.diag > 0: print(f'Listening for connection on port {port}')
        server.listen()
        self.connection, addr = server.accept() # This socket is used for the new connection
        if self.diag > 0: print(f"Had connection from {addr}")
        self.data_buffer = bytearray()          # Reinit the receive buffer for a new connection
        server.close()                          # Don't need this one any more

    def add_action(self, op, action, asynch=False):
        """Add an action to be handled by the server
        
        Parameters
            op (str)   - The op-code for this action - e.g. "echo"
            action     - The function to call to handle the action.  
                         The function will be called with one parameter, which is typically a list or dictionary.
                         It should return something to return to the client, again typically a list or dictionary,
                         unless asynch=True
            asynch     - Don't return anything to the server
        Example
            def do_echo(params):
                print('performing echo', params)
                return params
            my_server.add_action('echo', do_echo)   # Add an echo action

        Raises
            RuntimeError

        """
        if any(e['op'] == op for e in self.action_list):
            raise RuntimeError('Duplicate in action list')
        self.action_list.append({'op': op, 'action': action, 'asynch': asynch})

    def main_loop(self, ip_addr, port=42424):
        """Server main loop - connect, then handle actions requested by client, then disconnect

        Also handles special op-codes:
            *drop   - disconnect from client
            *quit   - disconnect and close down

        Parameters
            ip_addr (str)   - The IPv4 address for the network, e.g. 127.0.0.1 for localhost
            port (int, opt) - The Tcp/ip port number to use, default 42424

        """
        listening = True
        while listening:
            self.connect(ip_addr, port)
            connected = True
            try:
                while connected:
                    try:
                        js = json.loads(self.wait_string())
                    except DisconnectionError:
                        connected = False
                        break

                    op = js[0]
                    if op == '*drop':
                        connected = False
                    elif op == '*quit':
                        connected = False
                        listening = False
                    else:
                        found = False
                        for action in self.action_list:
                            if action['op'] == op:
                                found = True
                                try:
                                    retval = action['action'](js[1])
                                    if not action['asynch']:
                                        self.send_string(json.dumps(('ok', retval))) 
                                except Exception as e:
                                    if not action['asynch']:
                                        self.send_string(json.dumps(('error', str(e))))
                        if not found:
                            self.send_string(json.dumps(('error', f'Bad op-code {op}')))
            finally:
                if self.diag > 0: print('Disconnecting')
                self.disconnect()

class ClientSocket(DPSocket):
    """Client socket inherits from DPSocket"""

    def __init__(self, recv_buflen=1024, diag=0):
        """ ClientSocket constructor

        Parameters
            recv_buflen (int, optional) - Receive buffer length, default 1024
            diag (int, optional)        - How much diagnostic information to give.
                                          0=none, 1=brief, 2=informative, 3=verbose (default 0)
        """
        super().__init__(recv_buflen, diag)

    def connect(self, ip_addr, port=42424):
        """Connect to a remote server

        Parameters        
            ip_addr (str)   - The IPv4 address for the network, e.g. 127.0.0.1 for localhost
            port (int, opt) - The Tcp/ip port number to use, default 42424

        """
        if self.connection:
            self.disconnect()
            if self.diag > 0: print('Only one client connection allowed - previous one closed')

        self.connection = socket.socket(socket.AF_INET, socket.SOCK_STREAM) # This socket is used for client connections

        #Use this is we start getting 'OSError: [Errno 98] EADDRINUSE'
        self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)

        self.connection.connect(socket.getaddrinfo(ip_addr, port)[0][-1])
        if self.diag > 0: print(f'Connected to server at {ip_addr}:{port}')

    def start_action(self, op, param=None):
        """Send a command to the server

        Use do_action in preference to this unless you have special requirements.

        Parameters
            op (str)            - The op-code for this action - e.g. "echo"
            param (optional)    - The parameter to send to the remote function, typically a list or dictionary.

        Example
            my_client.start_action('echo', 'Hello, world')
            
        """
        self.send_string(json.dumps((op, param)))

    def end_action(self):
        """Wait for server resonse
        
        Call after start_action to get a response from the server.
        Use do_action in preference to this unless you have special requirements.

        Returns
            retval              - The value returned, typically a list or dictionary
        
        Raises
            ServerError
        
        """
        retval = json.loads(self.wait_string())
        if retval[0] == 'error':
            raise ServerError(retval[1])
        elif retval[0] == 'ok':
            return retval[1]
        else:
            raise ServerError(f'Unexpected reply {retval}')

    def do_action(self, op, param=None):
        """Send a command and wait for a server response

        Parameters
            op (str)                - The op-code for this action - e.g. "echo"
            param (variable, opt)   - The parameter to send to the remove function, typically a list or dictionary.

        Returns
            retval (variable)       - The value returned, typically a list or dictionary

        Example
            print(my_client.start_action('echo', 'Hello, world'))
        
        """
        self.start_action(op, param)
        return self.end_action()

def server_main():
    # Server test - simple echo
    ss = ServerSocket(diag=1)

    def do_echo(param):
        print('performing echo', param)
        return param

    ss.add_action('echo', do_echo)

    try:
        ip_addr = ss.ensure_wifi()
        print(f'Listening on {ip_addr} - ^C to exit')
        ss.main_loop(ip_addr)
    except KeyboardInterrupt:
        print('Terminated by keyboard interrupt.')

def client_main():
    # Client test - simple echo
    cs = ClientSocket(diag=1)

    try:
        cs.ensure_wifi()
        ip_addr = input('Server IP address (e.g. 127.0.0.1 for localhost): ')
        cs.connect(ip_addr)
        while True:
            try:
                print(cs.do_action('echo', 'Hello, World'))
                sleep(1)
            except ServerError as e:
                print(f'Server error {e}')
    except KeyboardInterrupt:
        print("Terminated by keyboard interrupt")
    finally:
        print('Quitting')
        cs.disconnect()

if __name__== "__main__":
    # Run server test on "python dp_sockets.py server", else client test
    if len(sys.argv) > 1 and sys.argv[1].lower() == 'server':
        server_main() 
    else: 
        client_main()
