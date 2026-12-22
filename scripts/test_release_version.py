import unittest

from release_version import version_code


class VersionCodeTest(unittest.TestCase):
    def test_grows_with_the_version(self):
        tags = ["v0.0.1", "v0.1.0", "v0.999.999", "v1.0.0", "v1.0.10", "v1.2.0", "v10.0.0"]
        codes = [version_code(tag) for tag in tags]
        self.assertEqual(codes, sorted(set(codes)))
        self.assertEqual(version_code("v1.2.3"), 1002003)

    def test_a_testing_build_is_between_the_releases(self):
        tags = ["v1.1.0", "v1.1.900", "v1.2.0-testing.1", "v1.2.0-testing.2", "v1.2.0-testing.99", "v1.2.0"]
        codes = [version_code(tag) for tag in tags]
        self.assertEqual(codes, sorted(set(codes)))

    def test_rejects_other_tags(self):
        for tag in ["1.2.3", "v1.2", "v1.2.3-rc1", "v1.2.3-testing.1", "v2.0.0-testing.1", "v1.2.0-testing.0",
                    "v1.2.0-testing.100", "v1.2.0-testing", "v1.1000.0", "v01.0.0", "v0.0.0", "v1.2.3\n"]:
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                version_code(tag)


if __name__ == "__main__":
    unittest.main()
