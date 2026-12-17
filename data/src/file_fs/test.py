#!/usr/bin/python
# -*- coding: utf-8 -*-

# Hive Colony Framework
# Copyright (c) 2008-2024 Hive Solutions Lda.
#
# This file is part of Hive Colony Framework.
#
# Hive Colony Framework is free software: you can redistribute it and/or modify
# it under the terms of the Apache License as published by the Apache
# Foundation, either version 2.0 of the License, or (at your option) any
# later version.
#
# Hive Colony Framework is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
# Apache License for more details.
#
# You should have received a copy of the Apache License along with
# Hive Colony Framework. If not, see <http://www.apache.org/licenses/>.

__author__ = "João Magalhães <joamag@hive.pt>"
""" The author(s) of the module """

__copyright__ = "Copyright (c) 2008-2024 Hive Solutions Lda."
""" The copyright for the module """

__license__ = "Apache License, Version 2.0"
""" The license for the module """

import os
import shutil
import tempfile

import colony

from . import mocks
from . import system
from . import exceptions


class FileFSTest(colony.Test):
    """
    The file FS infra-structure test class, responsible
    for the returning of the associated tests.
    """

    def get_bundle(self):
        return (FileFSTestCase, ExceptionsTestCase)

    def set_up(self, test_case):
        colony.Test.set_up(self, test_case)

    def tear_down(self, test_case):
        colony.Test.tear_down(self, test_case)


class FileFSTestCase(colony.ColonyTestCase):
    """
    The file FS test case, verifying the file engine operations
    against a temporary directory used as the base path, placed
    under a parent directory that is outside of the base path.
    """

    @staticmethod
    def get_description():
        return "File FS test case"

    def setUp(self):
        colony.ColonyTestCase.setUp(self)
        self.temp_path = tempfile.mkdtemp()
        self.base_path = os.path.join(self.temp_path, "default")
        os.makedirs(self.base_path)
        self.connection = mocks.MockConnection(
            system.FsConnection("default", self.base_path)
        )

    def tearDown(self):
        shutil.rmtree(self.temp_path, ignore_errors=True)
        colony.ColonyTestCase.tearDown(self)

    def test_get(self):
        self.plugin.put_data(self.connection, b"hello", "images/hello.txt")

        file = self.plugin.get(self.connection, "images/hello.txt")
        try:
            self.assertEqual(file.read(), b"hello")
        finally:
            file.close()

        # verifies that a file outside of the base path can't be retrieved
        # through relative path segments, even when the file exists
        self._write_outside("secret.txt", b"secret")
        self.assertRaises(
            exceptions.InvalidPath, self.plugin.get, self.connection, "../secret.txt"
        )
        self.assertRaises(
            exceptions.InvalidPath, self.plugin.get, self.connection, "/../secret.txt"
        )
        self.assertRaises(
            exceptions.InvalidPath,
            self.plugin.get,
            self.connection,
            "images/../../secret.txt",
        )

        # verifies that the raised error names the requested path, never
        # exposing the (absolute) base path of the file engine
        raised = False
        try:
            self.plugin.get(self.connection, "/../secret.txt")
        except exceptions.InvalidPath as exception:
            raised = True
            self.assertEqual(exception.message, "outside of base path: ../secret.txt")
            self.assertEqual(str(exception).count(self.temp_path), 0)
        self.assertEqual(raised, True)

    def test_delete(self):
        self.plugin.put_data(self.connection, b"hello", "images/hello.txt")
        self.plugin.delete(self.connection, "images/hello.txt")

        self.assertEqual(self.plugin.exists(self.connection, "images/hello.txt"), False)

        # verifies that a file outside of the base path can't be removed
        # and that the file is kept in the file system
        self._write_outside("secret.txt", b"secret")
        self.assertRaises(
            exceptions.InvalidPath,
            self.plugin.delete,
            self.connection,
            "../secret.txt",
        )
        self.assertEqual(
            os.path.exists(os.path.join(self.temp_path, "secret.txt")), True
        )

        # verifies that the base path itself can't be removed, through any
        # of the names that resolve to it, the base path being kept
        for name in ("", "/", ".", "images/.."):
            self.assertRaises(
                exceptions.InvalidPath, self.plugin.delete, self.connection, name
            )
        self.assertEqual(os.path.isdir(self.base_path), True)

        raised = False
        try:
            self.plugin.delete(self.connection, "images/..")
        except exceptions.InvalidPath as exception:
            raised = True
            self.assertEqual(exception.message, "base path itself: images/..")
        self.assertEqual(raised, True)

    def test_put(self):
        source_path = self._write_outside("source.txt", b"hello")
        self.plugin.put(self.connection, source_path, "images/hello.txt")

        file = self.plugin.get(self.connection, "images/hello.txt")
        try:
            self.assertEqual(file.read(), b"hello")
        finally:
            file.close()

        # verifies that the file can't be copied to a path outside of
        # the base path, neither creating the file nor its directory
        self.assertRaises(
            exceptions.InvalidPath,
            self.plugin.put,
            self.connection,
            source_path,
            "../images/hello.txt",
        )
        self.assertEqual(os.path.exists(os.path.join(self.temp_path, "images")), False)

    def test_put_file(self):
        file = colony.legacy.BytesIO(b"hello")
        self.plugin.put_file(self.connection, file, "images/hello.txt")

        self.assertEqual(self.plugin.size(self.connection, "images/hello.txt"), 5)

        # verifies that the file can't be written to a path outside of
        # the base path, neither creating the file nor its directory
        file = colony.legacy.BytesIO(b"hello")
        self.assertRaises(
            exceptions.InvalidPath,
            self.plugin.put_file,
            self.connection,
            file,
            "../images/hello.txt",
        )
        self.assertEqual(os.path.exists(os.path.join(self.temp_path, "images")), False)

    def test_put_data(self):
        self.plugin.put_data(self.connection, b"hello", "/images/hello.txt")

        self.assertEqual(self.plugin.size(self.connection, "images/hello.txt"), 5)

        # verifies that the data can't be written to a path outside of
        # the base path, neither creating the file nor its directory
        self.assertRaises(
            exceptions.InvalidPath,
            self.plugin.put_data,
            self.connection,
            b"hello",
            "/../../images/hello.txt",
        )
        self.assertRaises(
            exceptions.InvalidPath,
            self.plugin.put_data,
            self.connection,
            b"hello",
            "../images/hello.txt",
        )
        self.assertEqual(os.path.exists(os.path.join(self.temp_path, "images")), False)

        # verifies that the data can't be written as the base path itself
        for name in ("", "images/.."):
            self.assertRaises(
                exceptions.InvalidPath,
                self.plugin.put_data,
                self.connection,
                b"hello",
                name,
            )
        self.assertEqual(os.path.isdir(self.base_path), True)

    def test_put_data_relative(self):
        cwd = os.getcwd()
        try:
            # changes the current working directory to the base path and
            # uses a base path that is relative to it, normalized to the
            # current directory (`.`) as one with no context name would be
            os.chdir(self.base_path)
            connection = mocks.MockConnection(system.FsConnection("", "./"))
            self.plugin.put_data(connection, b"hello", "images/hello.txt")

            self.assertEqual(self.plugin.exists(connection, "images/hello.txt"), True)
            self.assertEqual(
                os.path.exists(os.path.join(self.base_path, "images", "hello.txt")),
                True,
            )

            # verifies that the data can't be written outside of the
            # relative base path, nor reach the files outside of it
            self.assertRaises(
                exceptions.InvalidPath,
                self.plugin.put_data,
                connection,
                b"hello",
                "../images/hello.txt",
            )
            self.assertRaises(
                exceptions.InvalidPath,
                self.plugin.exists,
                connection,
                "../default_other/secret.txt",
            )
            self.assertEqual(
                os.path.exists(os.path.join(self.temp_path, "images")), False
            )
        finally:
            os.chdir(cwd)

    def test_list(self):
        self.plugin.put_data(self.connection, b"hello", "images/hello.txt")
        self.plugin.put_data(self.connection, b"world", "images/world.txt")

        self.assertEqual(
            sorted(self.plugin.list(self.connection, "images")),
            ["hello.txt", "world.txt"],
        )
        self.assertEqual(self.plugin.list(self.connection, ""), ["images"])

        # verifies that a directory outside of the base path can't be listed
        self.assertRaises(
            exceptions.InvalidPath, self.plugin.list, self.connection, ".."
        )
        self.assertRaises(
            exceptions.InvalidPath, self.plugin.list, self.connection, "images/../.."
        )

    def test_size(self):
        self.plugin.put_data(self.connection, b"hello", "images/hello.txt")

        self.assertEqual(self.plugin.size(self.connection, "images/hello.txt"), 5)

        # verifies that the size of a file outside of the base path
        # can't be retrieved, even when the file exists
        self._write_outside("secret.txt", b"secret")
        self.assertRaises(
            exceptions.InvalidPath, self.plugin.size, self.connection, "../secret.txt"
        )

    def test_mtime(self):
        self.plugin.put_data(self.connection, b"hello", "images/hello.txt")

        self.assertEqual(
            type(self.plugin.mtime(self.connection, "images/hello.txt")), float
        )

        # verifies that the modification timestamp of a file outside
        # of the base path can't be retrieved, even when the file exists
        self._write_outside("secret.txt", b"secret")
        self.assertRaises(
            exceptions.InvalidPath, self.plugin.mtime, self.connection, "../secret.txt"
        )

    def test_exists(self):
        self.plugin.put_data(self.connection, b"hello", "images/hello.txt")

        self.assertEqual(self.plugin.exists(self.connection, "images/hello.txt"), True)
        self.assertEqual(self.plugin.exists(self.connection, "/images/hello.txt"), True)
        self.assertEqual(
            self.plugin.exists(self.connection, "images/missing.txt"), False
        )

        # verifies that a directory is considered to exist, so that its
        # retrieval as a file fails with the error of the file system (not
        # being reported as a file that does not exist)
        self.assertEqual(self.plugin.exists(self.connection, "images"), True)
        self.assertRaises(IOError, self.plugin.get, self.connection, "images")

        # verifies that the relative path segments that keep the path
        # under the base path are accepted, as the path is normalized
        self.assertEqual(
            self.plugin.exists(self.connection, "images/../images/hello.txt"), True
        )

        # verifies that the base path itself is not verified as a file, its
        # existence being verified as the one of a directory instead
        self.assertRaises(
            exceptions.InvalidPath, self.plugin.exists, self.connection, ""
        )

        # verifies that the existence of a file outside of the base path
        # can't be verified, including the ones of a directory that shares
        # the prefix of the base path (eg: a sibling directory)
        self._write_outside("secret.txt", b"secret")
        self._write_outside("default_other/secret.txt", b"secret")
        self.assertRaises(
            exceptions.InvalidPath, self.plugin.exists, self.connection, "../secret.txt"
        )
        self.assertRaises(
            exceptions.InvalidPath,
            self.plugin.exists,
            self.connection,
            "../default_other/secret.txt",
        )
        self.assertRaises(
            exceptions.InvalidPath,
            self.plugin.exists,
            self.connection,
            "../missing.txt",
        )

    def test_exists_directory(self):
        self.plugin.put_data(self.connection, b"hello", "images/hello.txt")

        self.assertEqual(self.plugin.exists_directory(self.connection, "images"), True)
        self.assertEqual(self.plugin.exists_directory(self.connection, "/images"), True)
        self.assertEqual(self.plugin.exists_directory(self.connection, "images/"), True)
        self.assertEqual(self.plugin.exists_directory(self.connection, ""), True)
        self.assertEqual(
            self.plugin.exists_directory(self.connection, "missing"), False
        )

        # verifies that a file is not considered to be a directory, so
        # that its listing is reported as a directory that does not exist
        self.assertEqual(
            self.plugin.exists_directory(self.connection, "images/hello.txt"), False
        )

        # verifies that the existence of a directory outside of the base
        # path can't be verified, including the parent of the base path
        self.assertRaises(
            exceptions.InvalidPath,
            self.plugin.exists_directory,
            self.connection,
            "..",
        )
        self.assertRaises(
            exceptions.InvalidPath,
            self.plugin.exists_directory,
            self.connection,
            "images/../../",
        )

    def _write_outside(self, file_name, data):
        file_path = os.path.join(self.temp_path, file_name)
        directory_path = os.path.dirname(file_path)
        if not os.path.isdir(directory_path):
            os.makedirs(directory_path)
        file = open(file_path, "wb")
        try:
            file.write(data)
        finally:
            file.close()
        return file_path


class ExceptionsTestCase(colony.ColonyTestCase):
    @staticmethod
    def get_description():
        return "File FS exceptions test case"

    def test_file_fs_exception(self):
        exception = exceptions.FileFSException()

        self.assertTrue(isinstance(exception, colony.ColonyException))
        self.assertEqual(exception.message, None)

    def test_invalid_path(self):
        exception = exceptions.InvalidPath("../images/hello.png")

        self.assertTrue(isinstance(exception, exceptions.FileFSException))
        self.assertEqual(exception.message, "../images/hello.png")
        self.assertEqual(exception.status_code, 400)
        self.assertEqual(str(exception), "Invalid path - ../images/hello.png")
