import json
import unittest
from unittest.mock import Mock

from scripts.sync_project import OWNER, TITLE, sync


class TestProject(unittest.TestCase):
    def test_sync(self):
        projects = []
        existing = []
        added = []
        created = []

        def cli(*args):
            match args[:2]:
                case ("api", "user"):
                    return OWNER
                case ("project", "list"):
                    return json.dumps({"projects": projects})
                case ("project", "create"):
                    created.append(True)
                    projects.append({"number": 8, "title": TITLE})
                    return json.dumps(projects[0])
                case ("project", "link"):
                    self.assertEqual(args[2], "8")
                case ("project", "item-list"):
                    return json.dumps({"items": existing})
                case ("issue", "list"):
                    return json.dumps([{"url": "story"}])
                case ("project", "item-add"):
                    added.append(args[-1])
                    existing.append({"content": {"url": args[-1]}})
                case _:
                    self.fail(args)

        self.assertEqual(sync(cli), sync(cli))
        self.assertEqual(added, ["story"])
        self.assertEqual(len(created), 1)

    def test_other_account(self):
        cli = Mock(return_value="other-account")
        with self.assertRaises(SystemExit):
            sync(cli)
        cli.assert_called_once()
