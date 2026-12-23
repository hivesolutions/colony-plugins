# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

* The character set and the collation of the connection to the database can now be retrieved, for every database engine - [hivesolutions/omni#498](https://github.com/hivesolutions/omni/issues/498)
* The encoding of the database can now be retrieved as named by the database itself - [#83](https://github.com/hivesolutions/colony-plugins/issues/83)
* Private entity fields (eg: secrets), left out of the maps of the entities unless explicitly requested by name, and never filtered or sorted by the requests - [hivesolutions/omni#453](https://github.com/hivesolutions/omni/issues/453)
* Error reporting to Sentry for any MVC based solution, covering controllers, the HTTP stack and background tasks - [#38](https://github.com/hivesolutions/colony-plugins/issues/38)
* Request, user and breadcrumb context in the reported errors, with sensitive values withheld unless explicitly enabled - [#38](https://github.com/hivesolutions/colony-plugins/issues/38)
* Reported errors now describe the operating system, the installed package versions, the plugin manager and the process in which they happened - [#38](https://github.com/hivesolutions/colony-plugins/issues/38)
* Reported errors now describe the session, the user, the device and the complete request in which they happened, including its address, headers and endpoint - [#38](https://github.com/hivesolutions/colony-plugins/issues/38)
* Sessions now keep the time at which they were created
* Concrete table inheritance as an alternative strategy for entity hierarchies, trading storage for reads without joins - [#25](https://github.com/hivesolutions/colony-plugins/issues/25)
* Support for switching the inheritance strategy of every entity hierarchy at once, for migration and debugging purposes
* Tool to migrate existing entity hierarchies between inheritance strategies, with backup, validation and dry-run
* New `get_connection_address()` method in `RESTRequest` with proxy header resolution (`X-Forwarded-For`, `X-Client-IP`, `X-Real-IP`) and IPv6-mapped IPv4 cleanup (`::ffff:` prefix removal)
* New `get_connection_address()` method in `HTTPRequest` and `WSGIRequest` to provide a uniform interface for retrieving client connection address
* Optional `resolve` and `cleanup` parameters in `RESTRequest.get_address()` for controlling proxy resolution and IPv6 cleanup
* Tests for `get_connection_address()`, `get_address()`, and `get_port()` across REST, service HTTP, and WSGI modules
* Exception handling in `validated` decorator to catch `ControllerValidationError` raised during function execution and route to `validation_failed` handler
* Tests for the `validated` decorator covering pre-validation failures, in-function exception catching, re-raise behavior, and flag management
* New AT invoice management methods in ATClient: `change_invoice_status()`, `delete_invoice()`, `query_invoices()`, and `get_at_invoices()` for complete invoice lifecycle management
* New constants for AT invoice query operations: `QUERY_BASE_URL`, `QUERY_BASE_TEST_URL`, and `QUERY_WSDL_URL`
* Tests for `get_at_invoices()` method covering both populated and empty invoice responses
* Method `get_certificate_common_name()` in ATClient to extract the Common Name (CN) from the certificate's subject field
* Support for context-specific ASN.1 types in BER library, enabling X.509 certificate parsing
* Bit string padding removal implementation in BER library
* Test case for certificate PEM loading in PKCS1 module
* Regression tests for session GC and translate_result fixes in REST plugin
* New `DEBUG_SQL` configuration option (default `True`) to control debug-level SQL query logging in MySQL, SQLite, and PostgreSQL engine plugins
* Tests covering session ACL validation and the ACL template predicates in the MVC utilities
* Documentation of the AT test mode in the resources README, covering the hardcoded test credentials, the `AT_TEST_MODE` switch, the test endpoints and how to diagnose an authentication failure
* Debug logging of the AT submission, recording the target URL with the version of the specification and the status code of the response, with the body of a rejected response added so that the reason for the rejection becomes diagnosable
* Unit test suite for the template engine, covering parsing, rendering, inheritance and localization
* Template compiler that translates templates into bytecode, falling back to the previous rendering for the constructs it does not cover - [#33](https://github.com/hivesolutions/colony-plugins/issues/33)
* New `TEMPLATE_COMPILER` configuration option (default `True`) to control the compilation of templates
* New `DB_SYNCHRONOUS` configuration option (default `2`) to control the synchronization of the writes of the SQLite databases to the disk, `0` running the tests in seconds on busy disks - [#61](https://github.com/hivesolutions/colony-plugins/issues/61)
* Option to have a file or directory that does not exist reported with the same not found error for every file storage engine
* Communication of the end of a series of documents to AT - [#314](https://github.com/hivesolutions/omni/issues/314)
* Entity manager tests running against MySQL (MariaDB) and PostgreSQL, besides SQLite - [#54](https://github.com/hivesolutions/colony-plugins/issues/54)
* Version of the database server, as reported by the database itself, for every engine of the entity manager - [#71](https://github.com/hivesolutions/colony-plugins/issues/71)
* Documentation of every configuration value in the README, grouped by area with its type, default and description, as in the README of Colony and Omni - [#75](https://github.com/hivesolutions/colony-plugins/issues/75)
* New `SESSION_KEEP` configuration option (default `False`) to keep the sessions in development mode when the MVC service plugins are unloaded, as clearing a store shared by other processes (eg: Redis) flushes all of its sessions - [#73](https://github.com/hivesolutions/colony-plugins/issues/73)
* Tests for `handle_rest_request()` and `unload_mvc_service_plugin()` in `MVC` covering the clearing of the sessions in development mode - [#73](https://github.com/hivesolutions/colony-plugins/issues/73)
* Review of every pull request by Claude
* New `SESSION_BGSAVE` configuration option (default `False`) to have the Redis based sessions make the Redis server save its whole dataset to disk on every session write, as before - [hivesolutions/infra-bemisc#113](https://github.com/hivesolutions/infra-bemisc/issues/113)
* Tests for the loading and the flushing of the Redis based sessions - [hivesolutions/infra-bemisc#113](https://github.com/hivesolutions/infra-bemisc/issues/113)

### Changed

* Case insensitive searches on MySQL and MariaDB databases now follow the collation of the database and use its indexes, making the prefix searches several hundred times faster on large tables - [#83](https://github.com/hivesolutions/colony-plugins/issues/83)
* Failing queries on MySQL and MariaDB databases are no longer repeated, unless the connection to the database was lost - [#83](https://github.com/hivesolutions/colony-plugins/issues/83)
* Redis based sessions no longer make the Redis server save its whole dataset to disk on every session write, which multiplied its disk writes - [hivesolutions/infra-bemisc#113](https://github.com/hivesolutions/infra-bemisc/issues/113)
* Client errors, such as requests for resources that do not exist, are no longer reported to Sentry - [#38](https://github.com/hivesolutions/colony-plugins/issues/38)
* Entity logging methods now defer the formatting of the message until it is effectively logged
* Reading entities is now substantially faster, as the resolution of the relations, of the attributes and of their types is performed once per query instead of once per row
* Template rendering is now around 3.9 times faster for typical pages and about 2.4 times faster for content heavy ones
* Parsed templates are now cached and reused, with the cache being refreshed whenever the template file changes on disk
* Service polling in `service_utils` now auto-selects the best available mechanism: `epoll` on Linux, `kqueue` on BSD/macOS, `poll` on other Unix systems, and `select` as fallback
* Implemented `EpollPolling` using `select.epoll()`, `KqueuePolling` using `select.kqueue()`, and `Epoll2Polling` using `select.poll()` as alternatives to `SelectPolling`, removing the 1024 file descriptor limit on supported platforms
* Client I/O polling in `client_utils` now uses the same platform-aware strategy via a new `poll_socket()` function, replacing direct `select.select()` calls in `_receive()` and `_send()` and removing the 1024 fd limit for epoll/kqueue/poll backends while preserving the guard for the `select` fallback
* Replaced short-circuit conditional clauses with explicit conditional statements in the MVC utilities for better readability
* Updated the AT test webservice certificate (`certificate.crt`), private key (`key.pem`) and source bundle (`TesteWebservices.pfx`) to the version published on 2026-07-10, valid until 2027-01-06, replacing the previous one that expired on 2026-07-18
* Faster JSON serialization of API responses and web pages, producing the exact same output as before
* Generation of RSA keys with an odd size or with less than 10 bits is now refused, as such keys could not have the requested size
* Names of the tables of the entity classes cached per class, instead of being converted on every query - [#57](https://github.com/hivesolutions/colony-plugins/issues/57)
* Faster reading of the entity attributes that hold dictionaries, a path taken by almost every entity operation - [#63](https://github.com/hivesolutions/colony-plugins/issues/63)
* Relations of the entities that are loaded but empty are no longer loaded again unless the reload is forced - [#69](https://github.com/hivesolutions/colony-plugins/issues/69)
* Python release candidate removed from the continuous integration pipeline
* Latest version of the checkout action in the CI workflows
* Python 3.15 in the continuous integration pipeline
* Titles in the steps of the CI workflows
* Line endings of the files normalized to LF

### Fixed

* Files of the file system storage engine can no longer be read, written or removed outside of its storage folder - [hivesolutions/omni#522](https://github.com/hivesolutions/omni/issues/522)
* Texts with emoji can now be saved and searched on MySQL and MariaDB databases, instead of failing or being stored as question marks - [#83](https://github.com/hivesolutions/colony-plugins/issues/83)
* Lost connections to MySQL and MariaDB databases are now replaced by new ones, instead of failing the query that found them lost - [#83](https://github.com/hivesolutions/colony-plugins/issues/83)
* Listing filters of JSON requests now include the filters of their JSON data once it's read (eg: the ones set by the controllers), together with the ones of the query string
* JSON requests without a body are now read as empty data instead of failing
* Listing filters given as a single value of the query string no longer fail the request
* Exporting the entities with to many relations no longer fails under Python 2
* Files stored with the zip file storage engine can now be retrieved
* Diagnostics gathering no longer fails when a request ends with an error - [#38](https://github.com/hivesolutions/colony-plugins/issues/38)
* A request that fails before it starts being handled is now logged instead of being reported only to the client - [#38](https://github.com/hivesolutions/colony-plugins/issues/38)
* Sentry error reporting now starts with the application instead of staying installed but inactive - [#38](https://github.com/hivesolutions/colony-plugins/issues/38)
* Applications configured to report errors to Sentry no longer fail to start - [#38](https://github.com/hivesolutions/colony-plugins/issues/38)
* Secure connections to servers hosting multiple domains, such as Sentry, no longer fail during the handshake - [#38](https://github.com/hivesolutions/colony-plugins/issues/38)
* Enabling the sending of the request contents to Sentry no longer silently stops the reporting of errors - [#38](https://github.com/hivesolutions/colony-plugins/issues/38)
* Errors whose report includes non ASCII characters, such as accented names, are no longer rejected by Sentry - [#38](https://github.com/hivesolutions/colony-plugins/issues/38)
* Handling of a SOAP fault returned by the AT, whose code is a qualified name instead of a number, which raised a `ValueError` instead of the expected `ATAPIError` and discarded the fault message explaining the failure
* Printing of an AT API error whose code is not a number, which raised a `TypeError` and hid the message of the error from the logs and the tracebacks

* A template included by another one now resolves its own relative includes against the directory it lives in
* Templates whose file name has no extension are no longer rejected with an internal error
* The else branch of a template condition is now taken when the tested value is undefined
* Containment checks in template conditions now compare the operands in the expected order
* Ordering comparisons in template conditions no longer fail when one of the values is missing, such as in the receipts of old documents
* Filter and method arguments containing special characters are no longer silently discarded
* Commas inside quoted template arguments no longer split them into separate arguments
* Template output is no longer corrupted when a variable encoding is configured
* Printing values now works when the evaluation based rendering mode is used
* Malformed template tags now report a template error instead of an internal failure
* Nested lists are no longer wrapped in quotes when printed
* A nested loop no longer overwrites the loop variables of the loop that contains it
* The start index of an iteration is now honoured instead of failing, including when it is zero
* The first and last flags of an iteration now follow the position of the iteration instead of its start index
* Checking that a value is not contained in an empty sequence now takes the expected branch
* An end tag without a matching open tag now reports a template error instead of an internal failure
* Templates loaded without an explicit encoding no longer fail to be parsed
* Socket file descriptor leak in `client_utils` caused by unbounded reconnection attempts in `_send()`, stale socket references in `_reconnect_connection_socket()`, and missing cleanup of closed connections in `get_client_connection()` that could lead to "filedescriptor out of range in select()" errors
* Added unit tests for `poll_socket()`, `ClientConnection` lifecycle, I/O paths, and `_process_exception()` in `client_utils`; extended `MockSocket` with `fileno()`, close tracking, and configurable recv/send data
* Socket file descriptor leak in `service_utils` where accepted sockets could be orphaned when handler exceptions occurred for pending (handshake) or partially registered connections, and where `remove_socket()` could skip cleanup on missing map entries
* Race condition in `RESTSession.gc()` and `ShelveSession.gc()` that caused `RuntimeError: dictionary changed size during iteration` when expiring sessions during garbage collection
* Missing return statement in `REST.translate_result()` that caused the method to not return a value when no encoder name was specified
* Serializing a date value to JSON no longer fails
* Values based on custom list and map types now serialize with their contents instead of their method names
* Incorrect `super()` call in `RedisSession.unload()` that referenced `ShelveSession` instead of `RedisSession`
* Added type validation for unpickled sessions in `RedisSession.get_s()` to prevent potential security issues from malformed session data
* BER unpacker now properly handles unknown type numbers by falling back to sequence (constructed) or octet string (primitive) unpacking
* Certificate DER parsing now correctly extracts RSA public key from SubjectPublicKeyInfo structure
* Certificate parser now handles optional version field correctly, supporting both v1 certificates (no version) and v2/v3 certificates
* Sorting a list by an unknown field, such as one sent by a translated page, now keeps the default order instead of failing - [#47](https://github.com/hivesolutions/colony-plugins/issues/47)
* Filtering a list by a field of a related entity defined in another module no longer discards the filtered value
* Requests for addresses that no service handles are now answered with a not found error instead of an internal error, and are no longer reported to Sentry
* Generated RSA keys now always have the requested size, instead of sometimes being a few bits shorter
* Paged queries without a start record are now valid for MySQL and MariaDB, starting at the first record - [#52](https://github.com/hivesolutions/colony-plugins/issues/52)
* Queries with an undefined range, or with a range that is not a number, no longer fail with a type error
* Destroying a MySQL data source no longer fails - [#54](https://github.com/hivesolutions/colony-plugins/issues/54)
* A failed backup of a MySQL or PostgreSQL data source no longer leaves a partial backup behind - [#54](https://github.com/hivesolutions/colony-plugins/issues/54)
* A backup of a MySQL data source no longer waits for the transactions writing to it, nor blocks their writes - [#54](https://github.com/hivesolutions/colony-plugins/issues/54)
* Entity manager tests use a data source of their own, no longer removing or dropping the database of the application whose tests run in the same process - [#59](https://github.com/hivesolutions/colony-plugins/issues/59)
* A backup of a MySQL data source reaches a server listening on a port other than the default one - [#59](https://github.com/hivesolutions/colony-plugins/issues/59)
* An entity value equal to the description of its attribute, such as a metadata value, is now read as it is instead of failing or reading as unloaded - [#63](https://github.com/hivesolutions/colony-plugins/issues/63)
* Reading an attribute of an entity that no longer exists in the data source now fails with an error naming the attribute, instead of one about an undefined value - [#63](https://github.com/hivesolutions/colony-plugins/issues/63)
* Deleting an entity now notifies it through its delete hooks, instead of failing or calling its saving hooks - [#65](https://github.com/hivesolutions/colony-plugins/issues/65)
* Changing a relation of an entity to another entity no longer changes the entity it previously referenced - [#77](https://github.com/hivesolutions/colony-plugins/issues/77)
