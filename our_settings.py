""" Simple settings class for Raspberry Pi V0.4, DaveP Nov 26 
    Dave Parkinson, dhparki@outlook.com
"""

import os, json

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
