import socket
import unittest

from pilot.tests import netguard


def setUpModule():
    netguard.block()


def tearDownModule():
    # Leave the guard on for any module that runs after this one.
    netguard.block()


class NetguardTests(unittest.TestCase):
    def setUp(self):
        netguard.block()

    def test_connect_refused(self):
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            with self.assertRaises(netguard.NetworkBlocked):
                s.connect(("127.0.0.1", 9))
            with self.assertRaises(netguard.NetworkBlocked):
                s.connect_ex(("127.0.0.1", 9))
        finally:
            s.close()

    def test_create_connection_refused(self):
        with self.assertRaises(netguard.NetworkBlocked):
            socket.create_connection(("127.0.0.1", 9), timeout=1)

    def test_getaddrinfo_refused(self):
        with self.assertRaises(netguard.NetworkBlocked):
            socket.getaddrinfo("example.invalid", 443)

    def test_blocked_is_an_oserror(self):
        self.assertTrue(issubclass(netguard.NetworkBlocked, OSError))

    def test_block_is_idempotent_and_unblock_restores(self):
        netguard.block()
        netguard.block()
        self.assertTrue(netguard.is_blocked())
        netguard.unblock()
        self.assertFalse(netguard.is_blocked())
        self.assertIsNot(socket.create_connection, netguard._refuse)
        netguard.block()
        self.assertIs(socket.create_connection, netguard._refuse)


if __name__ == "__main__":
    unittest.main()
