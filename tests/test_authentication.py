import unittest

from services.authentication import _hash_password, _verify_password


class AuthenticationTests(unittest.TestCase):
    def test_password_hash_verifies_without_storing_plaintext(self):
        password = "correct horse battery staple"
        encoded_hash = _hash_password(password)

        self.assertNotIn(password, encoded_hash)
        self.assertTrue(_verify_password(password, encoded_hash))
        self.assertFalse(_verify_password("incorrect password", encoded_hash))

    def test_short_password_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "at least 12"):
            _hash_password("short")


if __name__ == "__main__":
    unittest.main()
