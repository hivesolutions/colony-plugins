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

import time
import threading

import colony

try:
    import MySQLdb
except ImportError:
    import pymysql

    MySQLdb = pymysql

ENGINE_NAME = "mysql"
""" The name of the engine currently in execution
it's going to be used to identify the system """

ISOLATION_LEVEL = "read committed"
""" The isolation level to be used in the connections
created by the driver, this isolation level should ensure
compatibility with the expected behavior """

SLOW_QUERY_TIME = 25
""" The minimum time in milliseconds before a query is
considered to be slow and a warning message should be logger
into the currently attached logger (for debugging) """

DEAD_LOCK_DELAY = 2.5
""" The delay (in seconds) in between restarting operations
due to possible dead locks in the data source transaction """

IGNORE_ERRORS = (1112,)
""" The list of errors that are considered warning only
and that should be ignores, but a warning log message
should be display in the log as they may creates some
problems in the normal execution of the system """

CONNECTION_ERRORS = (2000, 2006, 2013, 2027)
""" The sequence containing the list of error that are
considered to be connection related and for which the
connection should be reset and a reconnection attempted """

MYSQL_CONNECTION_ERRORS = (4031,)
""" The sequence containing the list of errors that are
considered to be connection related only under MySQL (eg:
the inactivity timeout of MySQL 8.0.24+), as MariaDB uses
the same codes for some of its own (unrelated) errors """

DEAD_LOCK_ERRORS = (1213,)
""" The sequence that defines the codes describing errors
related with possible dead lock situations (rollback) """

ENCODING_ALIAS = dict(utf8mb3="utf8", utf8mb4="utf8")
""" A map that establish an alias relation between the MySQL
specific encoding and more standard representation of them,
allowing Python to working properly """

CHARSET_ALIAS = dict(utf8="utf8mb3")
""" A map that establish an alias relation between the legacy
names of the MySQL character sets and their current names, used
to compare the character set of a collation with the one of the
connection (eg: utf8_general_ci is a collation of utf8mb3) """

CHARSET_LEGACY = dict(utf8mb3="utf8")
""" A map that establish a relation between the current names of
the MySQL character sets and their legacy names, the ones used in
the connection as understood by every driver (eg: PyMySQL < 1.1,
the one of Python 2.7, doesn't know utf8mb3) and server """

UNICODE_CHARSETS = ("utf8mb3", "utf8mb4", "ucs2", "utf16", "utf32")
""" The sequence of the MySQL unicode character sets, the ones of
the collations with no character set in their name (eg: the
uca1400_ai_ci collation of MariaDB) """


class EntityMySQL(colony.System):
    """
    The entity MySQL class.
    """

    def get_engine_name(self):
        return ENGINE_NAME

    def get_internal_version(self):
        return MySQLdb.get_client_info()

    def create_engine(self, entity_manager):
        return MySQLEngine(self, entity_manager)


class MySQLEngine(object):
    """
    The engine class that handles all the adaptation
    process from the general entity manager structures
    to the specifications of the data source.
    """

    mysql_system = None
    """ The reference to the "owning" system entity """

    entity_manager = None
    """ The reference to the "owning" entity manager """

    def __init__(self, mysql_system, entity_manager):
        self.mysql_system = mysql_system
        self.entity_manager = entity_manager

    def get_engine_name(self):
        return ENGINE_NAME

    def get_internal_version(self):
        return MySQLdb.get_client_info()

    def get_server_version(self):
        query = self._server_version_query()
        cursor = self.execute_query(query)
        try:
            result = self._server_version_result(cursor)
        finally:
            cursor.close()
        return result

    def get_host(self):
        connection = self.entity_manager.get_connection()
        host = connection._host

        if ":" in host:
            hostname, port_string = host.split(":")
            host_tuple = (hostname, int(port_string))
        else:
            host_tuple = (host, 3306)

        return host_tuple

    def get_database_size(self):
        connection = self.entity_manager.get_connection()
        query = self._database_size_query(connection._database)
        cursor = self.execute_query(query)
        try:
            result = self._database_size_result(cursor)
        finally:
            cursor.close()
        return result

    def get_query_encoding(self):
        connection = self.entity_manager.get_connection()
        _connection = connection._connection
        encoding = _connection.get_query_encoding()
        return encoding

    def get_database_encoding(self, alias=True):
        connection = self.entity_manager.get_connection()
        _connection = connection._connection
        encoding = _connection.get_database_encoding(alias=alias)
        return encoding

    def get_database_collation(self):
        connection = self.entity_manager.get_connection()
        _connection = connection._connection
        collation = _connection.get_database_collation()
        return collation

    def get_insensitive_collate(self):
        # retrieves the character set of the connection (the one of the
        # database) and the default (case insensitive) collation for it,
        # the one of the database so that the filters compare as the
        # columns do (using their indexes), used in case there's none in
        # the configuration, an (explicitly) empty value leaving it out
        encoding = self.get_database_encoding(alias=False)
        db_default = self._default_collate(encoding)
        db_collate = colony.conf("DB_COLLATE", db_default)
        db_insensitive_collate = colony.conf("DB_INSENSITIVE_COLLATE", db_collate)
        if not db_insensitive_collate:
            return None

        # verifies that the collation is one of the character set of the
        # connection, as MySQL refuses any other (eg: utf8_general_ci under
        # utf8mb4) failing every case insensitive filter, and if that's not
        # the case falls back to the default collation (with a warning)
        if not self._is_collate_of(db_insensitive_collate, encoding):
            self.mysql_system.warning(
                "[%s] [invalid collate] %s is not of %s, using %s"
                % (ENGINE_NAME, db_insensitive_collate, encoding, db_default)
            )
            db_insensitive_collate = db_default

        # names the collation by the legacy name of its character set (eg:
        # utf8_general_ci), the one used in the connection, so that both are
        # read the same way by the server (eg: utf8 as utf8mb3, or as utf8mb4
        # without UTF8_IS_UTF8MB3 in the old mode of MariaDB)
        return self._legacy_collate(db_insensitive_collate)

    def get_connection_charset(self):
        connection = self.entity_manager.get_connection()
        _connection = connection._connection
        charset = _connection.get_charset()
        return charset

    def apply_types(self, types_map):
        types_map["text"] = "longtext"
        types_map["data"] = "longtext"
        types_map["metadata"] = "longtext"

    def connect(self, connection, parameters={}):
        db_prefix = parameters.get("db_prefix", "")
        db_suffix = parameters.get("db_suffix", "default")
        db_prefix = colony.conf("DB_PREFIX", db_prefix)
        db_suffix = colony.conf("DB_SUFFIX", db_suffix)
        db_default = db_prefix + db_suffix if db_prefix else self.entity_manager.id
        host = parameters.get("host", "localhost")
        port = parameters.get("port", 3306)
        user = parameters.get("user", "root")
        password = parameters.get("password", "root")
        database = parameters.get("database", db_default)
        isolation = parameters.get("isolation", ISOLATION_LEVEL)
        url = colony.conf("DB_URL", None)
        if url:
            url_p = colony.legacy.urlparse(url)
            host = url_p.hostname
            port = url_p.port
            user = url_p.username
            password = url_p.password
            database = url_p.path.strip("/")
        host = colony.conf("DB_HOST", host)
        port = colony.conf("DB_PORT", port, cast=int)
        user = colony.conf("DB_USER", user)
        password = colony.conf("DB_PASSWORD", password)
        database = colony.conf("DB_NAME", database)
        isolation = colony.conf("DB_ISOLATION", isolation)
        show_sql = colony.conf("SHOW_SQL", False, cast=bool)
        show_slow_sql = colony.conf("SHOW_SLOW_SQL", True, cast=bool)
        debug_sql = colony.conf("DEBUG_SQL", True, cast=bool)
        connection._connection = MySQLConnection(
            host=host,
            port=port,
            user=user,
            password=password,
            database=database,
            isolation=isolation,
        )
        connection._transaction_level = 0
        connection._user = user
        connection._host = host
        connection._database = database
        connection._isolation = isolation
        connection._show_sql = show_sql
        connection._show_slow_sql = show_slow_sql
        connection._debug_sql = debug_sql
        connection.open()

    def disconnect(self, connection):
        _connection = connection._connection
        _connection.close()
        connection.close()

    def reconnect(self):
        connection = self.entity_manager.get_connection()
        _connection = connection._connection
        _connection.reopen()

    def is_empty_transaction(self):
        connection = self.entity_manager.get_connection()
        _connection = connection._connection
        return _connection.is_empty_transaction()

    def destroy(self):
        connection = self.entity_manager.get_connection()
        self._execute_query_t("drop database %s" % connection._database).close()
        self._execute_query_t("create database %s" % connection._database).close()

        # retrieves the current available connection
        # and "disconnects" it (no latter access will
        # be possible)
        connection = self.entity_manager.get_connection()
        self.disconnect(connection)

    def begin(self):
        connection = self.entity_manager.get_connection()
        _connection = connection._connection
        _connection.push_transaction()

    def commit(self):
        # retrieves the current connection from the associated
        # entity manager and then retrieves the internal database
        # connection for data access (logic retrieval)
        connection = self.entity_manager.get_connection()
        _connection = connection._connection

        # in case the current transaction level is zero it's
        # not a valid situation as not transaction is open, must
        # raise an exception alerting for the situation
        is_empty_transaction = _connection.is_empty_transaction()
        if is_empty_transaction:
            raise RuntimeError("invalid transaction level, commit without begin")

        # pops the current transaction, decrementing the current
        # transaction level by one, this will release a transaction
        # level from the stack
        _connection.pop_transaction()

        is_empty_transaction = _connection.is_empty_transaction()
        if not is_empty_transaction:
            return False
        self._commit()
        return True

    def rollback(self):
        # retrieves the current connection from the associated
        # entity manager and then retrieves the internal database
        # connection for data access (logic retrieval)
        connection = self.entity_manager.get_connection()
        _connection = connection._connection

        # checks if the current connection has been closed in the middle
        # for such situation the current method should return, it's not
        # possible to perform the rollback operation
        is_close = _connection.is_close()
        if is_close:
            return False

        # in case the current transaction level is zero it's
        # not a valid situation as not transaction is open, must
        # raise an exception alerting for the situation
        is_empty_transaction = _connection.is_empty_transaction()
        if is_empty_transaction:
            raise RuntimeError("invalid transaction level, rollback without begin")

        # pops the current transaction, decrementing the current
        # transaction level by one, this will release a transaction
        # level from the stack
        _connection.pop_transaction()

        # checks the current transaction for empty state in case
        # it's not empty there is no need to rollback the transaction
        # because it's an inner level and no effect should be made
        is_empty_transaction = _connection.is_empty_transaction()
        if not is_empty_transaction:
            return False

        # runs the "rollback" command in the underlying data base
        # layer, executes the "rollback" operation
        self._rollback()
        return True

    def lock(self, entity_class, id_value=None, fields=None, lock_parents=True):
        # retrieves the table name and id associated
        # with the entity class to be locked, these
        # values are going to be used to set the appropriate
        # values in the field name and value keys
        table_name = entity_class.get_name()
        table_id = entity_class.get_id()

        # checks if the provided id values is going
        # to be considered into the locking (row locking)
        # or if the locking is going to be table level
        id_value_valid = not id_value == None

        # validates that the id value is valid as an id
        # attribute, type validation (security consideration)
        if id_value_valid:
            entity_class._validate_value(table_id, id_value)

        # converts the table id value into the appropriate
        # SQL representation for query usage (casting) this
        # is only done in case the id value is considered valid
        id_sql_value = (
            id_value_valid and entity_class._get_sql_value(table_id, id_value) or None
        )

        # retrieves the complete set of parents from the entity class
        # and default to an empty sequence in case the lock parents flag
        # is not set (no parents to be locked)
        parents = entity_class.get_all_parents() if lock_parents else ()

        # iterates over all the parents from the current entity class
        # to lock their respective table so that the entity is protected
        # in all it's levels oh inheritance
        for parent in parents:
            # locks the table associated with the current parent class
            # the lock may be row level or table level (depending on
            # the definition or not of the id value)
            parent_table_name = parent.get_name()
            self.lock_table(
                parent_table_name, {"field_name": table_id, "field_value": id_sql_value}
            )

        # locks the table associated with the current entity class
        # the lock may be row level or table level (depending on
        # the definition or not of the id value)
        self.lock_table(
            table_name, {"field_name": table_id, "field_value": id_sql_value}
        )

    def lock_table(self, table_name, parameters):
        query = self._lock_table_query(table_name, parameters)
        self.execute_query(query).close()

    def has_definition(self, entity_class):
        connection = self.entity_manager.get_connection()
        query = self._has_definition_query(connection._database, entity_class)
        cursor = self.execute_query(query)
        try:
            result = self._has_definition_result(entity_class, cursor)
        finally:
            cursor.close()
        return result

    def has_table_definition(self, table_name):
        connection = self.entity_manager.get_connection()
        query = self._has_table_definition_query(connection._database, table_name)
        cursor = self.execute_query(query)
        try:
            result = self._has_table_definition_result(table_name, cursor)
        finally:
            cursor.close()
        return result

    def execute_query(self, query, cursor=None, retries=3):
        """
        Executes the given query using the provided cursor
        or "inside" a new cursor context in case none is
        provided.

        An additional parameter (retries) is used to control
        if the connection should be retries if there's a
        connection related issue.

        :type query: String
        :param query: The query that is going to be executed
        in the current engine.
        :type cursor: Cursor
        :param cursor: The cursor that is going to be execute
        the query in the engine, this cursor must have been
        created for this engine.
        :type retries: int
        :param retries: The current number of retries pending
        for the execution of the query. This is used to solve
        the reconnection related issues.
        :rtype: Cursor
        :return: The cursor that was used for the query execution
        it must be closed in the outside context.
        """

        # retrieves the current connection from the associated
        # entity manager and then retrieves the internal database
        # connection for data access (logic retrieval)
        connection = self.entity_manager.get_connection()
        _connection = connection._connection

        # gathers the name of the data base for which the query
        # is going to be executed (helps with debug operations)
        database = _connection.get_database()
        database = str(database)

        # saves the original query as it can be used to output
        # the unicode encoded query in case of exception
        query_o = query

        # encodes the provided query into the appropriate
        # representation for MySQL execution
        query = self._encode_query(query)

        # selects the best string representation of the query
        # based on the Python version
        query_s = query_o if colony.legacy.PYTHON_3 else query

        # creates a new cursor to be used in case one
        # is required, for usage
        cursor = cursor or _connection.cursor()

        try:
            # prints a debug message about the query that is going to be
            # executed under the MySQL engine (for debugging purposes)
            if connection._debug_sql:
                self.mysql_system.debug(
                    "[%s] [%s] %s" % (ENGINE_NAME, database, query_s)
                )

            # in case the current connections requests that the SQL string
            # should be displayed it's printed to the logger properly
            if connection._show_sql:
                self.mysql_system.info(
                    "[%s] [%s] %s" % (ENGINE_NAME, database, query_s)
                )

            # takes a snapshot of the initial time for the
            # the query, this is going to be used to detect
            # the queries that are considered slow
            initial = time.time()

            # executes the query in the current cursor context
            # for the engine, in case there's an exception during
            # the execution of the query the query is logged
            try:
                cursor.execute(query)
            except Exception:
                self.mysql_system.info(
                    "[%s] [%s] [exception] %s" % (ENGINE_NAME, database, query_s)
                )
                raise
            final = time.time()

            # verifies if the timing for the current executing query
            # is too high (slow query) and if it's prints a warning
            # message as this may condition the way the system behaves
            delta = int((final - initial) * 1000)
            is_slow = delta > SLOW_QUERY_TIME
            if is_slow and connection._show_slow_sql:
                self.mysql_system.info(
                    "[%s] [%s] [%d ms] %s" % (ENGINE_NAME, database, delta, query_s)
                )

            # triggers a notification about the SQL query execution that
            # has just been performed (should contain also the time in ms)
            colony.notify_g("sql.executed", query_s, ENGINE_NAME, delta)
        except MySQLdb.OperationalError as exception:
            # unpacks the exception arguments into code and
            # message so that it may be used for code verification
            # and then checks if the transaction empty (no pending
            # transaction is currently open)
            code, _message = exception.args
            is_empty = self.is_empty_transaction()
            is_valid = is_empty

            # verifies if the code is defined as a connection related
            # value (the ones of MySQL only under a MySQL server) and in
            # case it's tries to reconnect, closing the cursor while its
            # connection is still open, as some of the drivers (eg:
            # mysqlclient) fail to close the cursor of a closed connection,
            # replacing the original error
            is_connection = code in CONNECTION_ERRORS or (
                code in MYSQL_CONNECTION_ERRORS and not self._is_mariadb()
            )
            if is_connection:
                self.mysql_system.warning(
                    "[%s] [%s] [connection lost] %s" % (ENGINE_NAME, database, query)
                )
                cursor.close()
                self.reconnect()

            # verifies if the code is defined as a dead lock
            # related value and if that's the case cancels the current
            # cursor and raises an request for operation restart
            if code in DEAD_LOCK_ERRORS:
                self.mysql_system.warning(
                    "[%s] [%s] [dead lock] %s" % (ENGINE_NAME, database, query)
                )
                cursor.close()
                raise colony.OperationRestart(
                    "MySQL dead lock, restarting top-level operation",
                    delay=DEAD_LOCK_DELAY,
                    exception=exception,
                )

            # in case there's no transaction pending (in the middle of
            # execution) and the connection was lost (and re-opened) tries
            # to re-execute the (original) query with a new cursor, as the
            # current one belonged to the closed connection, otherwise raises
            # an error, indicating the issue with the query, as any other error
            # (eg: interrupted query, illegal mix of collations) would repeat
            if is_valid and is_connection and retries:
                return self.execute_query(query_o, retries=retries - 1)
            # otherwise closes the current cursor and re-raises the exception
            # to the upper layer (for proper handling)
            else:
                cursor.close()
                raise
        except MySQLdb.InternalError as exception:
            # in case the error code is related with a dead lock
            # then the current operation should be re-started by
            # raising a proper exception to the top layers (owners)
            code, message = (
                exception.args if len(exception.args) > 1 else (None, exception.args[0])
            )
            if code in DEAD_LOCK_ERRORS:
                self.mysql_system.warning(
                    "[%s] [%s] [dead lock] %s" % (ENGINE_NAME, database, query)
                )
                cursor.close()
                raise colony.OperationRestart(
                    "MySQL dead lock, restarting top-level operation",
                    delay=DEAD_LOCK_DELAY,
                )

            # by default runs the typical cursor closing operation and
            # then re-raises the exception to the top levels
            cursor.close()
            raise
        except MySQLdb.ProgrammingError as exception:
            # unpacks the message and the code from the exception and
            # then verifies if this error is meant to be ignored and in
            # case it's prints a warning message but does not fails, otherwise
            # raises the exception as this should break the current code
            code, message = (
                exception.args if len(exception.args) > 1 else (None, exception.args[0])
            )
            if code in IGNORE_ERRORS:
                self.mysql_system.warning(message)
            else:
                cursor.close()
                raise
        except:
            # closes the cursor (safe closing) and re-raises
            # the exception, to the top layers so that the
            # proper handling of the error is done
            cursor.close()
            raise

        # returns the cursor to be used to retrieve
        # the resulting values from the query execution
        return cursor

    @property
    def connection(self):
        connection = self.entity_manager.get_connection()
        _connection = connection._connection
        return _connection.connection

    @property
    def transaction_level(self):
        connection = self.entity_manager.get_connection()
        _connection = connection._connection
        return _connection.transaction_level

    @property
    def is_empty(self):
        return self.transaction_level == 0

    def _commit(self):
        connection = self.entity_manager.get_connection()
        _connection = connection._connection
        _connection.commit()

        # calls the commit handlers and then
        # resets all the handlers to the original state
        connection.call_commit_handlers()
        connection.reset_handlers()

    def _rollback(self):
        connection = self.entity_manager.get_connection()
        _connection = connection._connection
        _connection.rollback()

        # calls the rollback handlers and then
        # resets all the handlers to the original state
        connection.call_commit_handlers()
        connection.reset_handlers()

    def _execute_query_t(self, query, cursor=None):
        """
        Executes the given query using the provided cursor
        or "inside" a new cursor context in case none is
        provided.

        This method executes the query inside an "exclusive"
        transaction context that is created "just" for the
        query execution.

        :type query: String
        :param query: The query that is going to be executed
        in the current engine.
        :type cursor: Cursor
        :param cursor: The cursor that is going to be execute
        the query in the engine, this cursor must have been
        created for this engine.
        :rtype: Cursor
        :return: The cursor that was used for the query execution
        it must be closed in the outside context.
        """

        # encodes the provided query into the appropriate
        # representation for MySQL execution
        query = self._encode_query(query)

        # begins a new transaction context for the
        # execution of the query
        self.begin()

        try:
            # executes the query in the current context
            # the failure will result in a "rollback" and
            # the success in a commit, the cursor is saved
            # for latter return
            cursor = self.execute_query(query, cursor)
        except:
            # rolls back the current transaction because
            # the query failed to execute, then re-raises
            # the exception to the upper level
            self.rollback()
            raise
        else:
            # commits the current transaction because there
            # was success in execution
            self.commit()

        # returns the cursor to be used to retrieve
        # the resulting values from the query execution
        return cursor

    def _database_size_query(self, database_name):
        # creates the query for the calculation of the database
        # size according to the requested database name
        query = (
            "select sum(data_length + index_length) size from information_schema.tables where table_schema = '%s'"
            % database_name
        )

        # returns the generated database size query
        return query

    def _database_size_result(self, cursor):
        # selects all the elements from the cursor the
        # database size should be the first element, then
        # closes the cursor
        try:
            counts = cursor.fetchall()
        finally:
            cursor.close()

        # retrieves the database size as the first element
        # of the first retrieved row
        database_size = counts[0][0]

        # returns the result of the retrieval of the database
        # size from the data source
        return database_size

    def _server_version_query(self):
        # creates the query for the retrieval of the version
        # of the database server
        query = "select version()"

        # returns the generated server version query
        return query

    def _server_version_result(self, cursor):
        # selects all the elements from the cursor the
        # server version should be the first element, then
        # closes the cursor
        try:
            versions = cursor.fetchall()
        finally:
            cursor.close()

        # retrieves the server version as the first element
        # of the first retrieved row
        server_version = versions[0][0]

        # returns the result of the retrieval of the server
        # version from the data source
        return server_version

    def _collate_query(self):
        # retrieves the insensitive collation of the connection (the one
        # of the database by default) and builds the collate clause with
        # it, an empty clause being returned when there's no collation
        collate = self.get_insensitive_collate()
        return "collate %s" % collate if collate else ""

    def _is_collate_of(self, collate, encoding):
        # retrieves the character set of the collation from the prefix
        # of its name and compares it with the provided one, ignoring the
        # case (as MySQL does) and resolving the legacy names of both (eg:
        # utf8 as utf8mb3), the collations with no character set in their
        # name (eg: uca1400_ai_ci) being of any of the unicode character sets
        charset = collate.split("_", 1)[0].lower()
        charset = CHARSET_ALIAS.get(charset, charset)
        encoding = encoding.lower()
        encoding = CHARSET_ALIAS.get(encoding, encoding)
        if charset == "uca1400":
            return encoding in UNICODE_CHARSETS
        return charset == encoding

    def _default_collate(self, encoding):
        # retrieves the default collation of the database and uses it as
        # the default insensitive collation, so that the filters compare as
        # the columns do (using their indexes), unless it's case sensitive
        # or of another character set (eg: forced encoding), for which the
        # general (insensitive) collation of the character set is used
        collation = self.get_database_collation()
        is_default = self._is_collate_of(collation, encoding) and collation.endswith(
            "_ci"
        )
        return collation if is_default else encoding + "_general_ci"

    def _is_mariadb(self):
        # verifies if the server of the current connection is a MariaDB
        # one, from the information of the server kept by the (driver)
        # connection, available even after a connection related error
        server_info = self.connection.get_server_info()
        return "MariaDB" in server_info

    def _legacy_collate(self, collate):
        # names the collation by the legacy name of its character set (eg:
        # utf8_general_ci for utf8mb3_general_ci), ignoring the case of its
        # name, the collations of the other character sets being kept as is
        charset, separator, name = collate.partition("_")
        charset = CHARSET_LEGACY.get(charset.lower(), charset)
        return charset + separator + name

    def _index_query(self, entity_class, attribute_name, index_type="hash"):
        # retrieves the associated table name
        # as the "name" of the entity class
        table_name = entity_class.get_name()

        # creates the table index query for the table
        # name associated with the entity class
        query = self._table_index_query(table_name, attribute_name, index_type)

        # returns the generated "index" query
        return query

    def _table_index_query(self, table_name, attribute_name, index_type="hash"):
        # constructs the index name from the various components of it, note
        # that the value is truncated to the maximum length possible, this
        # may create problem with duplicated index naming (requires caution)
        index_name = "%s_%s_%s" % (table_name, attribute_name, index_type)
        index_name = index_name[-64:]

        # creates the buffer to hold the query and populates it with the
        # base values of the query (base index of the table)
        query_buffer = colony.StringBuffer()
        query_buffer.write(
            "create index %s on %s(%s) using %s"
            % (index_name, table_name, attribute_name, index_type)
        )

        # retrieves the "final" query value from
        # the query (string) buffer
        query = query_buffer.get_value()

        # returns the generated "index" query
        return query

    def _lock_table_query(self, table_name, parameters):
        # retrieves the field name and value from the
        # parameters these is going to be used in the
        # locking query for locking the provided table
        field_name = parameters.get("field_name", None)
        field_value = parameters.get("field_value", None)

        # retrieves the list of fields (names) to be locked
        # in the table (can't be accessed)
        fields = parameters.get("fields", None)

        # constructs the fields part of the query separated
        # by commas, in case no set of fields is provided all
        # the table fields are locked (uses "wildcard")
        fields_string = fields and ", ".join(fields) or "*"

        # creates the buffer to hold the query and populates it with the
        # base values of the query (selecting the table for update in
        # the required field values will lock the appropriate rows)
        query_buffer = colony.StringBuffer()
        query_buffer.write("select %s from %s" % (fields_string, table_name))
        if field_name and field_value:
            query_buffer.write(" where %s = %s" % (field_name, field_value))
        query_buffer.write(" for update")

        # retrieves the "final" query value from
        # the query (string) buffer
        query = query_buffer.get_value()

        # returns the generated "locking" query
        return query

    def _has_definition_query(self, database_name, entity_class):
        # retrieves the associated table name
        # as the "name" of the entity class
        table_name = entity_class.get_name()

        # creates the buffer to hold the query and populates it with the
        # base values of the query (base definition of the table)
        query_buffer = colony.StringBuffer()
        query_buffer.write(
            "select count(*) from information_schema.tables where table_schema = '%s' and table_name = '%s'"
            % (database_name, table_name)
        )

        # retrieves the "final" query value from
        # the query (string) buffer
        query = query_buffer.get_value()

        # returns the generated "dropping" query
        return query

    def _has_definition_result(self, entity_class, cursor):
        # selects all the counts for the table in the database
        # this values should be an integer, then closes the cursor
        try:
            counts = cursor.fetchall()
        finally:
            cursor.close()

        # checks if there is at least one count records
        # for the table definition
        has_table_definition = counts and counts[0][0] > 0

        # returns the result of the test for the table
        # definition in the current context
        return has_table_definition

    def _has_table_definition_query(self, database_name, table_name):
        # creates the buffer to hold the query and populates it with the
        # base values of the query (base definition of the table)
        query_buffer = colony.StringBuffer()
        query_buffer.write(
            "select count(*) from information_schema.tables where table_schema = '%s' and table_name = '%s'"
            % (database_name, table_name)
        )

        # retrieves the "final" query value from
        # the query (string) buffer
        query = query_buffer.get_value()

        # returns the generated "dropping" query
        return query

    def _has_table_definition_result(self, table_name, cursor):
        # selects all the counts for the table in the database
        # this values should be an integer, the closes the cursor
        try:
            counts = cursor.fetchall()
        finally:
            cursor.close()

        # checks if there is at least one count records
        # for the table definition
        has_table_definition = counts and counts[0][0] > 0

        # returns the result of the test for the table
        # definition in the current context
        return has_table_definition

    def _encode_query(self, query):
        """
        Encodes the provided query into the appropriate format
        to be used by the database engine (MySQL) for processing.

        The encoding process is required to avoid possible problems
        with the automatic decoding of the MySQL library.

        :type query: String/Unicode
        :param query: The query to be encoded into the appropriate
        data type for execution in MySQL.
        :rtype: String
        :return: The query string encoded in to the appropriate data
        format for MySQL execution.
        """

        # in case the current query is not encoded in an unicode
        # it's considered to be already encoded and no encoding
        # process occurs
        if not type(query) == colony.legacy.UNICODE:
            return query

        # retrieves the current database encoding and then
        # uses it to encode the query into the proper query
        # representation (string normalization), then returns
        # it to the caller method for downstream processing
        database_encoding = self.get_query_encoding()
        query = query.encode(database_encoding)
        return query

    def _resolve_operator(self, operator):
        return operator

    def _is_serializable(self):
        connection = self.entity_manager.get_connection()
        return connection._isolation == "serializable"

    def _escape_slash(self):
        return True

    def _allow_cascade(self):
        return True

    def _allow_alter_drop(self):
        return False

    def _allow_for_update(self):
        return True


class MySQLConnection(object):
    """
    Class representing an abstraction on top of
    the MySQL connection, to provide necessary
    abstraction features.
    This features include: thread connection abstraction
    transaction stack retrieval, etc.
    """

    host = None
    """ The current (remote) host for the connection this
    can be used to control the access to the remote database """

    port = None
    """ The current (remote) port for the connection this
    can be used to control the access to the remote database """

    user = None
    """ The name of the user (username) to be used in the
    authentication process for the connection """

    password = None
    """ The password of the user to be used in the
    authentication process for the connection """

    database = None
    """ The database to be used during the connection """

    isolation = None
    """ The isolation level that is currently in use
    for the connection, may be changed at run-time """

    transaction_level_map = {}
    """ The map associating the MySQL connection with the
    transaction depth (nesting) level """

    connections_map = {}
    """ The map associating the thread identifier with the
    connection """

    def __init__(
        self,
        host="localhost",
        port=3306,
        user="root",
        password="root",
        database="default",
        isolation=ISOLATION_LEVEL,
    ):
        self.host = host
        self.port = port
        self.user = user
        self.password = password
        self.database = database
        self.isolation = isolation

        self.transaction_level_map = {}
        self.connections_map = {}

    def get_connection(self, create=True):
        # retrieves the thread identifier for the
        # current executing thread, then uses it
        # to retrieve the corresponding connection
        thread_id = threading.current_thread().ident
        connection = self.connections_map.get(thread_id, None)

        # in case a connection is not available for the
        # current thread, and the create flag is set
        # a new one must be created (singleton pattern)
        if not connection and create:
            # creates a new connection and sets it in the
            # connections map for the current thread
            connection = MySQLdb.connect(
                host=self.host,
                port=self.port,
                user=self.user,
                passwd=self.password,
                db=self.database,
            )
            self.connections_map[thread_id] = connection

            # creates a new transaction context for the connection
            # in the current thread, setting the transaction level
            # to the pre-defined zero value
            self.transaction_level_map[connection] = 0

            # retrieves the encoding in use by the database, as named by
            # MySQL (eg: utf8mb4, never aliased as utf8, read as utf8mb3 by
            # the server), and then uses it as the character set to be used
            # in the communication with the database server, under its legacy
            # name if any (eg: utf8 for utf8mb3, unknown to older drivers),
            # note that a verification is previously done to ensure that the
            # method exists avoiding possible issues with the character setting
            # operation (set charset being the legacy name of the method)
            has_charset = hasattr(connection, "set_charset")
            has_character_set = hasattr(connection, "set_character_set")
            encoding = self.get_database_encoding(alias=False)
            encoding = CHARSET_LEGACY.get(encoding, encoding)
            if has_character_set and encoding:
                connection.set_character_set(encoding)
            elif has_charset and encoding:
                connection.set_charset(encoding)

            # retrieves the (default) collation of the database while the
            # connection is known to be open (as the encoding), caching it
            # for the collation of the case insensitive filters, so that no
            # query is needed for them (eg: on a lost connection)
            self.get_database_collation()

            # sets the isolation level for the connection as the one defined
            # to be the default one by the "driver"
            self._execute_query(
                "set session transaction isolation level %s" % self.isolation,
                connection=connection,
            ).close()

        # returns the correct connection
        # for the current thread
        return connection

    def ensure_connection(self):
        # by default ensure a connection is exactly the same operation
        # as the retrieving a singleton based connection
        self.get_connection()

    def close(self):
        # iterates over all the connection in the connections
        # map to closes them (will close all the connections)
        for _thread_id, connection in colony.legacy.iteritems(self.connections_map):
            # closes the current connection, disables
            # all the pending operations in the connection
            # with the remote database
            connection.close()

            # deletes the transaction level reference
            # for the connection in the transaction
            # level map (not going to be used anymore)
            del self.transaction_level_map[connection]

        # clears the connections map, eliminating
        # any pending connection reference
        self.connections_map.clear()

    def reopen(self):
        """
        Triggers the "forced" re-opening of the remote database connection
        for that it invalidates the connection closing it an dereferencing
        it in the internal structures.

        This method only invalidates the proper connection for the current
        thread all the other connection in the other threads remain open.
        """

        # retrieves the thread identifier for the
        # current executing thread, then uses it
        # to retrieve the corresponding connection
        thread_id = threading.current_thread().ident
        connection = self.connections_map.get(thread_id, None)

        # in case there is no connection defined for
        # the current context (thread) returns immediately
        if not connection:
            return

        # closes the connection, so that there is no more
        # communication with the connection, no reconnection
        # should be attempted on this "old" connection
        connection.close()

        # deletes the transaction level reference for the
        # connection in the transaction level map and then
        # removes the connection reference for the current
        # thread from the connections map
        del self.transaction_level_map[connection]
        del self.connections_map[thread_id]

    def cursor(self):
        connection = self.get_connection()
        return connection.cursor()

    def commit(self):
        connection = self.get_connection()
        connection.commit()

    def rollback(self):
        connection = self.get_connection()
        connection.rollback()

    def push_transaction(self):
        connection = self.get_connection()
        self.transaction_level_map[connection] += 1

    def pop_transaction(self):
        connection = self.get_connection()
        self.transaction_level_map[connection] -= 1

    def reset_transaction(self):
        connection = self.get_connection()
        self.transaction_level_map[connection] = 0

    def is_close(self):
        connection = self.get_connection(create=False)
        is_close = connection == None
        return is_close

    def is_empty_transaction(self):
        connection = self.get_connection()
        level = self.transaction_level_map[connection]
        is_empty_transaction = level == 0
        return is_empty_transaction

    def is_valid_transaction(self):
        connection = self.get_connection()
        is_valid_transaction = self.transaction_level_map[connection] >= 0
        return is_valid_transaction

    def get_database(self):
        return self.database

    def get_query_encoding(self):
        return "utf-8"

    def get_database_encoding(self, alias=True):
        # checks if the current object already contains the encoding
        # attribute set (the MySQL specific one) and if that's not the
        # case tries to obtain it from a configuration value and then
        # from the data source, caching it in the current object in lower
        # case, as MySQL names it (ignoring the case of the names)
        if not hasattr(self, "_encoding"):
            encoding = colony.conf("DB_ENCODING", None)
            if not encoding:
                query = self._database_encoding_query(self.database)
                cursor = self._execute_query(query)
                try:
                    encoding = self._database_encoding_result(cursor)
                finally:
                    cursor.close()
            self._encoding = encoding.lower()

        # tries to resolve any encoding alias so that the
        # encoding is resolved to a standard (Python) value
        encoding = self._encoding
        if alias:
            encoding = ENCODING_ALIAS.get(encoding, encoding)
        return encoding

    def get_database_collation(self):
        # checks if the current object already contains the collation
        # attribute set for such cases the retrieval is immediate
        if hasattr(self, "_collation"):
            return self._collation

        # retrieves the query to be used in the retrieval of the
        # database collation and executes it retrieving the
        # (default) collation used in the current database
        query = self._database_collation_query(self.database)
        cursor = self._execute_query(query)
        try:
            result = self._database_collation_result(cursor)
        finally:
            cursor.close()

        # caches the database collation into the current
        # connection object (no need to retrieve it again
        # from the data source) then returns it to the caller
        self._collation = result
        return result

    def get_charset(self):
        # retrieves the query to be used in the retrieval of the
        # character set and the collation of the connection and
        # executes it, retrieving them for the current connection
        query = self._charset_query()
        cursor = self._execute_query(query)
        try:
            result = self._charset_result(cursor)
        finally:
            cursor.close()

        # returns the character set and the collation of the
        # connection (eg: utf8mb4) to the caller method
        return result

    @property
    def connection(self):
        return self.get_connection()

    @property
    def transaction_level(self):
        connection = self.get_connection()
        return self.transaction_level_map[connection]

    def _database_encoding_query(self, database_name):
        query = (
            "select default_character_set_name from information_schema.schemata where schema_name = '%s'"
            % database_name
        )
        return query

    def _database_encoding_result(self, cursor):
        # selects all the elements from the cursor the
        # database encoding should be the first element
        # then closes the cursor
        try:
            counts = cursor.fetchall()
        finally:
            cursor.close()

        # retrieves the database encoding as the first element
        # of the first retrieved row
        database_encoding = counts[0][0]

        # returns the result of the retrieval of the database
        # encoding from the data source
        return database_encoding

    def _database_collation_query(self, database_name):
        query = (
            "select default_collation_name from information_schema.schemata where schema_name = '%s'"
            % database_name
        )
        return query

    def _database_collation_result(self, cursor):
        # selects all the elements from the cursor the
        # database collation should be the first element
        # then closes the cursor
        try:
            counts = cursor.fetchall()
        finally:
            cursor.close()

        # retrieves the database collation as the first element
        # of the first retrieved row
        database_collation = counts[0][0]

        # returns the result of the retrieval of the database
        # collation from the data source
        return database_collation

    def _charset_query(self):
        # creates the query for the retrieval of the character
        # set and the collation of the connection (session)
        query = "select @@character_set_connection, @@collation_connection"

        # returns the generated charset query
        return query

    def _charset_result(self, cursor):
        # selects all the elements from the cursor the
        # character set and the collation should be the
        # elements of the first row, then closes the cursor
        try:
            charsets = cursor.fetchall()
        finally:
            cursor.close()

        # retrieves the character set and the collation of the
        # connection from the first retrieved row
        connection_charset = tuple(charsets[0])

        # returns the result of the retrieval of the charset
        # of the connection from the data source
        return connection_charset

    def _execute_query(self, query, connection=None):
        # retrieves the current connection and creates
        # a new cursor object for query execution
        connection = connection or self.get_connection()
        cursor = connection.cursor()

        # executes the query using the current cursor
        # then closes the cursor avoid the leak of
        # cursor objects (memory reference leaking)
        try:
            cursor.execute(query)
        except:
            cursor.close()
            raise

        # returns the cursor that has just been created for
        # the execution of the requested query
        return cursor
