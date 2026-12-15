# dp_sockets.py

Simple TCP socket WiFi communication for Pi-to-Pi, Pi-to-Pico or Pico-to-Pico communication, with (insecure, dangerous) demo directory-mirror utility - Raspberry Pi, Pi Pico W, Python.

## Description

I needed a simple system for WiFi communication between Raspberry Pis and Picos, couldn't find one I liked, and ended up writing my own.  I'm putting it on GitHub in case anyone else finds it useful.  It should be possible to get it running on other Linux systems or indeed on Mac or Windows without too much adaptation - please let me know if you try this.

Included is a simple demo Pi-to-Pi or Pi-to-Pico utility allowing a complete directory to be mirrored from one system to another ("Phantom File Flinger").  PLEASE NOTE that this is not secure so should only be used on a secure internal network; also that it will completely replace any existing target directory structure, so should be used with caution, or not at all - just treat it as sample code.

## Installing

To use the library on Pico, you need to install dp_sockets.py on the Pico - e.g. using "SaveAs To Raspberry Pi Pico" from Thonny, or "Upload file to Pico" from Visual Studio Code.  Using the directory mirror utility requires dp_sockets.py to be installed on Pico, or simply in the same directory on Raspberry Pi; pff_client.py also requires our_utils.py to be in the same directory.

## Executing program

To test the server, use "python dp_sockets.py server"; to test the client use "python dp_sockets.py".  To run the directory-mirror sample server use "python pff_server.py"; to run the client use "python pff_client.py" (on Pi only, not Pico); directories will be mirrored client to server.

## Example

The following code runs a simple server on Pi or Pico that simply performs an echo back to the client - it is the same as the code executed by "python dp_sockets.py server".  If run on a Pico, it will prompt to connect to WiFi if necessary; on a Raspberry Pi it use any existing network connection.

```python
# dp_sockets test server
from dp_sockets import ServerSocket, DisconnectionError

ss = ServerSocket(diag=1)

def do_echo(param):
    print('performing echo', param)
    return param

ss.add_action('echo', do_echo)

try:
    ip_addr = ss.ensure_wifi()
    print(f'Listening on {ip_addr} - ^C to exit')
    ss.main_loop(ip_addr)
except DisconnectionError:
    print('Not connected.')
except KeyboardInterrupt:
    print('Terminated by keyboard interrupt.')

```
The following code can be run on a different (or the same) Pi or Pico as a client for the echo server -  it is the same as the code executed by "python dp_sockets.py".  Again, if run on a Pico, it will prompt to connect to WiFi if necessary.

```python
# dp_sockets test client
from dp_sockets import ClientSocket, ServerError
from time import sleep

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
```

## Documentation

There follows a summary of dp_sockets.py classes and methods.  For full details, see the docstrings in dp_sockets.py.

    class ServerSocket(recv_buflen=1024, diag=0)    - Server socket inherits from DPSocket
        Methods:
            connect(ip_addr, port=42424)    - As a server, listen for a client socket conenction on a given port
            add_action(op, action, asynch=False)    - Add an action to be handled by the server
            main_loop(ip_addr, port=42424)  - Server main loop - connect, then handle actions requested by client, then disconnect

    class ClientSocket(recv_buflen=1024, diag=0)    - Client socket inherits from DPSocket
        Methods:
            connect(ip_addr, port=42424)    - Connect to a remote server
            start_action(op, param=None)    - Send a command to the server
            end_action(self)                - Wait for server resonse
            do_action(op, param=None)       - Send a command and wait for a server response
                                            (combines start_action and end_action)

    class DPSocket(recv_buflen=1024, diag=0)    - Base class for client and server sockets
        Methods:
            cleanup()                       - Optional cleanup before exit - replaces __del__
            ensure_wifi()                   - Ensure WiFi connection on Pico, or any network on Pi
            disconnect()                    - Disconnect any current socket connection
        Lower-level methods:
            wait_string(maxlen = 0)         - Wait for a utf-8 string, with a zero delimiter
            wait_bytes(data_length)         - Wait for a specified amount of binary data
            wait_file(fname, data_length, buflen = 1024)    - Wait for a specified amount of binary data and write to a file
            send_string(string)             - Send a utf-8 string followed by a zero delimiter
            send_bytes(bytes)               - Send a byte stream
            send_file(fname, size=-1, bufsize=1024) - Send a file

    class DisconnectionError(Exception) - Special error for unexpeced disconnection

    class ServerError(Exception)        - General purpose error for something gone wrong on the server

## Authors

Most code hand-crafted (no AI!) by Dave Parkinson, dhparki@outlook.com
See credits in code for various borrowings

## Version History

    V0.3 First GitHub release July 26
    V0.4 Added available networks Oct 26
    V0.5 Added asynch option and optional cleanup Nov 26

## License

MIT License - Feel free to modify and distribute
