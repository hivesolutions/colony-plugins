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

import re
import os
import time
import shelve
import datetime
import threading

import colony

from . import exceptions

try:
    import ipaddress
except ImportError:
    ipaddress = None

REGEX_COMPILATION_LIMIT = 99
""" The regex compilation limit """

HANDLER_BASE_FILENAME = "/dynamic/rest/"
""" The handler base filename this is the base path
that is considered to be the prefix of the request """

HANDLER_EXTENSION = "py"
""" The handler extension """

HANDLER_FILENAME = "rest.py"
""" The handler filename """

HANDLER_NAME = "rest"
""" The handler name, to be used as the primary
identifier for the current handling infra-structure """

HANDLER_PORT = 80
""" The handler port, this is the default port value
meaning that additional configuration values may
change the port that is going to be used at runtime """

LOCALHOST_VALUES = ("localhost", "127.0.0.1", "::1")
""" The set defining the various string values that
may represent the localhost (hostname and ip addresses) """

DATE_FORMAT = "%a, %d %b %Y %H:%M:%S GMT"
""" The date format """

DEFAULT_EXPIRATION_DATE = "Thu, 01 Jan 1970 00:00:00 GMT"
""" The default expiration date """

DEFAULT_LANG_VALUE = "en"
""" The default lang value """

DEFAULT_EXPIRATION_DELTA_TIMESTAMP = 31536000
""" The default expiration delta timestamp, this value
is going to be used in the cookie to "notify" the client
about the expiration of it """

DEFAULT_TIMEOUT = 2419200
""" The default timeout (twenty eight days of life) to be
used, note that a "touch" operation on the session will
extend the session lifetime and ensure that there's
always the same time until expiration """

DEFAULT_MAXIMUM_TIMEOUT = DEFAULT_TIMEOUT * 64
""" The default maximum timeout (sixty four
times the timeout value) this is the hard limit on
the amount of time until for the expiration meaning
that this is the limit for the touch operation """

DEFAULT_TOUCH_SECURE_DELTA = 360
""" The default time delta used to introduce a security
factor in the timestamp used in the touching of the
(modified) date """

DEFAULT_DIRTY_INTERVAL = 600
""" The default amount of seconds that are going to be
considered valid as an interval to mark a session as
dirty for the new calculus of expire time, this value
avoids an exhaustion on flushing the session data """

SESSION_ALIAS = dict(file="shelve")
""" The map that associated simpler name with the alias
for the session engine resolution, this allows for more
intuitive naming of the session engine """


class REST(colony.System):
    """
    The REST (manager) class, the top level system class
    that handles the incoming REST requests.

    The current REST infra-structure supports both the service
    mode (remote method calls) and the typical routing.
    """

    matching_regex_list = []
    """ The list of matching regex to be used in
    route matching, this value will be iterated to
    try to find a good match for the incoming request """

    matching_regex_base_values_map = {}
    """ The map containing the base values for the
    various matching regex, this is going to be used at runtime
    to retrieve the base index in each partial resolution """

    rest_service_routes_map = {}
    """ The REST service routes map that associates the plugin
    identifier with a list containing the complete set of routes
    for it (used for the master regex construction) """

    plugin_id_plugin_map = {}
    """ The plugin id plugin map associating the identifier of
    the plugin with the concrete plugin """

    regex_index_plugin_id_map = {}
    """ The regex index plugin id map that associates a certain
    integer index value with the plugin identifier for handling """

    service_methods = []
    """ The service methods list, containing references to
    the complete set of methods that may be remotely called """

    service_methods_map = {}
    """ The service methods map associating the complete method
    name with the proper method object, to be called at runtime """

    force_ssl = False
    """ If the SSL verification must be performed as default for
    the requests associated with this handler """

    session_c = None
    """ The reference to the class that is going to be
    used for session creation and loading, this may
    not be defined and for such situations the default
    class is going to be used (in memory) """

    def __init__(self, plugin, session_c=None):
        colony.System.__init__(self, plugin)
        self.session_c = session_c or RedisSession
        self.matching_regex_list = []
        self.matching_regex_base_values_map = {}
        self.rest_service_routes_map = {}
        self.plugin_id_plugin_map = {}
        self.regex_index_plugin_id_map = {}
        self.service_methods = []
        self.service_methods_map = {}

        # determines if the SSL (secure) connection should be
        # enforced for connections associated with the request
        self.force_ssl = colony.conf("FORCE_SSL", False, cast=bool)

        # tries to retrieve the value of the session (engine) configuration
        # value and if there's success retrieves the proper class from the
        # dictionary of global values as the session class to be used
        session = colony.conf("SESSION", None)
        session = SESSION_ALIAS.get(session, session)
        if session:
            session = colony.to_camelcase(session)
            self.session_c = globals()[session + "Session"]

        # prints a debug message about the starting of the loading
        # of the session infra-structure (may block)
        self.debug("Loading %s session into system" % self.session_c.__name__)

        # tries to run the loading process for the currently
        # assigned session class in case it fails the session
        # class is changed to the fallback value and the proper
        # loading strategy is re-started for that session
        try:
            self.session_c.load()
        except Exception as exception:
            self.info(
                "Falling back to %s session, because of an error '%s'"
                % (RESTSession.__name__, colony.legacy.UNICODE(exception))
            )
            self.session_c = RESTSession
            self.session_c.load()

        # prints a message about the success in the loading of the session
        # infra-structure into the current system (as expected)
        self.debug("Successfully loaded %s session" % self.session_c.__name__)

    def get_handler_filename(self):
        """
        Retrieves the handler filename.

        :rtype: String
        :return: The handler filename.
        """

        return HANDLER_FILENAME

    def is_request_handler(self, request):
        """
        Retrieves if it's an handler for the given request.

        :type request: Request
        :param request: The request to be used in the test.
        :rtype: bool
        :return: If it's an handler for the given request.
        """

        # retrieves the request filename
        request_filename = request.uri

        # in case the handler base filename is in the start of the
        # request filename this is the correct handler for the request
        # otherwise it's not and an invalid value is returned
        if request_filename.find(HANDLER_BASE_FILENAME) == 0:
            return True
        else:
            return False

    def handle_request(self, request, retries=3):
        """
        Handles the given request, this is the main entry point
        for the handling of the request and the responsible for
        the creation and routing of the REST request.

        Multiple types of handling are possible ranging from remote
        procedure call ones to simple service ones.

        :type request: Request
        :param request: The request to be handled.
        :type retries: int
        :param retries: The number of retries to be used for the REST
        request execution of operation, so that it's possible to handle
        the operation restart exception.
        """

        # retrieves the REST encoder plugins, these values are going
        # to be set in the REST request that is going to be created
        rest_encoder_plugins = self.plugin.rest_encoder_plugins

        # retrieves the request filename as the URI of the provided
        # (native) request object
        request_filename = request.uri

        # retrieves the handler base filename length and removed that
        # part of the filename from it to create the resource path and
        # splits it around its own components
        handler_base_filename_length = len(HANDLER_BASE_FILENAME)
        resource_path = request_filename[handler_base_filename_length:]
        resource_path_splitted = resource_path.split("/")

        # retrieves the REST resource name and path name and then
        # splits the last name into its own components
        resource_name = resource_path_splitted[0]
        middle_path_name = resource_path_splitted[1:-1]
        last_path_name = resource_path_splitted[-1]
        last_path_name_splitted = last_path_name.rsplit(".", 1)
        last_path_name_splitted_length = len(last_path_name_splitted)

        # sets the default last path initial extension
        last_path_initial_extension = None

        # in case there is an extension defined in the path the name
        # and the extension are extracted from the split value
        if last_path_name_splitted_length >= 2:
            last_path_initial_name = last_path_name_splitted[0]
            last_path_initial_extension = last_path_name_splitted[1]

        # otherwise in case there's at least a name defined it's extracted
        # from the splitted value to be evaluated
        elif last_path_name_splitted_length == 1:
            (last_path_initial_name,) = last_path_name_splitted

        # as a fallback procedure an exception must be raised indicating
        # that the provided path for evaluation is invalid as it's not
        # defined according to the specification
        else:
            raise exceptions.InvalidPath(
                "invalid last path name value size: "
                + str(last_path_name_splitted_length)
            )

        # retrieves the encoder name from the extension provided
        # from the base URI
        encoder_name = last_path_initial_extension

        # constructs the REST path list using the partial names
        # that have been build from the base URI
        path_list = middle_path_name + [last_path_initial_name]

        # iterates continuously while there are retries pending to be
        # done for the current REST request execution
        while retries > 0:
            # decrements the number of pending retries as we're going
            # to perform one more retries in the current loop cycle
            retries -= 1

            # creates the REST request object that is going to be used
            # for the REST level handling this object encapsulates the
            # underlying server oriented object
            rest_request = RESTRequest(self, request)

            # sets a series of attributes in the REST request that may be
            # used latter for a series of operations
            rest_request.set_resource_name(resource_name)
            rest_request.set_path_list(path_list)
            rest_request.set_encoder_name(encoder_name)
            rest_request.set_rest_encoder_plugins(rest_encoder_plugins)

            # in case the request is meant to be handled by services a
            # special case is selected and a special handling is performed
            if resource_name == "services":
                # handles the request with the services request handler,
                # note that proper callback are called before and after
                # and that the operation restart exception is handled
                rest_request.pre_handle()
                try:
                    self.handle_rest_request_services(rest_request)
                except colony.OperationRestart as exception:
                    rest_request.post_handle()
                    time.sleep(exception.delay)
                    continue
                except BaseException as exception:
                    rest_request.except_handle(exception)
                    raise
                else:
                    rest_request.post_handle()

                # returns the control flow immediately as the operation has
                # been handled as expected for the services case
                return

            # otherwise it's a "general" request and the typical handling
            # strategy is going to be performed (as usual)
            else:
                # tries to run the classical request handling (routing)
                # strategy to find a proper plugin handler in case it
                # successes returns the controls flow (avoid exception)
                try:
                    result = self.try_rest_request_plugin(rest_request, resource_path)
                    if result:
                        return
                except colony.OperationRestart as exception:
                    time.sleep(exception.delay)
                    continue

            # raises the REST request not handled exception, because if the control
            # flow has reached this place no matching regex has able to handle the
            # request and so no service plugin was able to handle it
            raise exceptions.RESTRequestNotHandled(
                "no REST service plugin could handle the request"
            )

        # prints a simple informational message about the fact that there
        # are no more retries left for the execution of the REST request,
        # this is considered to be an abnormal situation
        self.info(
            "No more REST request handling operation retries left, aborting handling of '%s %s'"
            % (request.get_method(), request.uri)
        )

        # raises the REST request error exception, because if the control flow
        # has reached this parts of the code the maximum number of retry operations
        # have been performed for the current request and a low level exception
        # should be raised to better serialize the error
        raise exceptions.RESTRequestError("no more REST operation retries left")

    def handle_rest_request_services(self, rest_request):
        """
        Handles the REST request meant for services, these
        are special requests where the path of the request
        should be considered to be a method name and the
        parameter of the request arguments to the remote
        method. This is considered legacy operation mode
        and it's not recommended.

        :type rest_request: RESTRequest
        :param rest_request: The REST request to be handled,
        this request is going to be used for the resolution
        process of the remote method and for the passing of
        the proper parameters/arguments into it.
        """

        # in case the request has already been handled through
        # redirection, the control flow must be returned immediately
        if rest_request.redirected:
            return

        # retrieves the (underlying) request for the current
        # REST request, this value may be used latter for the
        # access to internal structures and then retrieves the
        # name of the "encoder" for the current request
        request = rest_request.get_request()
        encoder_name = rest_request.get_encoder_name()

        # retrieves the complete set of strings (items) that make
        # part of the current request's path and then joins them
        # with the "token" separator as the method name
        path_list = rest_request.get_path_list()
        method_name = ".".join(path_list)

        # in case there is a list methods request, this is considered
        # to be a special call and the result is "automatically" set
        # as the current set of service methods
        if method_name == "system.listMethods":
            result = self.service_methods

        # in case the method is current registered in the service methods
        # and is a valid method, the typical work flow is performed
        elif method_name in self.service_methods_map:
            # retrieves the rpc method using the provided method
            # name (this will fail in case the method does not exists)
            rpc_method = self.service_methods_map[method_name]

            # creates the arguments map, that will hold the various
            # arguments for the method call created from the request
            arguments_map = {}

            # iterates over all the variable names in the function
            # variables to try to map the arguments and the arguments
            for variable_name in rpc_method.func_code.co_varnames:
                if not variable_name in request.attributes_map:
                    continue

                # retrieves the variable value from the attributes map,
                # unquotes the variable value and sets the variable
                # value in the arguments map (as expected)
                variable_value = request.attributes_map[variable_name]
                variable_value = colony.unquote_plus(variable_value)
                arguments_map[variable_name] = variable_value

            # calls the rpc method with the arguments map created using
            # the various attributes from the request
            result = rpc_method(**arguments_map)

        # in case the method name is not valid must raise an exception
        # indicating the problem on the method name
        else:
            raise exceptions.InvalidMethod(
                "the method name " + method_name + " is not valid"
            )

        # serializes the result for the given encoder name retrieving
        # the content type and the translated result, these values are
        # going to be set in the request (as expected by specification)
        content_type, result_translated = self.translate_result(result, encoder_name)

        # sets the default (success) status code the content type
        # and the result (data) itself in the request, then runs
        # the flush operation on the request (to update it)
        rest_request.set_status_code(200)
        rest_request.set_content_type(content_type)
        rest_request.set_result_translated(result_translated)
        rest_request.flush()

    def try_rest_request_plugin(self, rest_request, resource_path):
        """
        Tries to run the request handling strategy (regex matching)
        for the complete set of REST request handling plugins.

        This should be an expensive operation (routing) and should
        be used with proper care.

        :type rest_request: RESTRequest
        :param rest_request: The REST request to be handled,
        this request is going to be used for the resolution
        process of the remote method and for the passing of
        the proper parameters/arguments into it.
        :type resource_path: String
        :param resource_path: The path part that is going to
        be used for the plugin resolution.
        :rtype: bool
        :return: If there was at least one registered plugin
        able to handle the provided request.
        """

        # in case the request has already been handled through
        # redirection, the control flow must be returned immediately
        if rest_request.redirected:
            return

        # iterates over all the matching regex in the matching regex list
        # to try to determined the proper one for handling
        for matching_regex in self.matching_regex_list:
            # retrieves the resource path match and in case there is
            # no valid resource path match, must continue the loop
            resource_path_match = matching_regex.match(resource_path)
            if not resource_path_match:
                continue

            # retrieves the base value for the matching regex and uses
            # the value together with the group regex to calculates the
            # REST service plugin index to be used in the plugin id retrieval
            base_value = self.matching_regex_base_values_map[matching_regex]
            group_index = resource_path_match.lastindex
            rest_service_plugin_index = base_value + group_index - 1
            plugin_id = self.regex_index_plugin_id_map[rest_service_plugin_index]
            rest_service_plugin = self.plugin_id_plugin_map[plugin_id]

            # handles the REST request using the REST service plugin,
            # note that proper callback are called before and after and
            # returns the control flow to the caller method immediately
            rest_request.pre_handle()
            try:
                not rest_request.redirected and rest_service_plugin.handle_rest_request(
                    rest_request
                )
            except colony.OperationRestart:
                raise
            except BaseException as exception:
                rest_request.except_handle(exception)
                raise
            else:
                rest_request.post_handle()
            return True

        # in case the control flow reaches this places there has been no processing
        # of the request and an invalid boolean value must be returned
        return False

    def is_active(self):
        """
        Tests if the service is active.

        :rtype: bool
        :return: If the service is active.
        """

        # retrieves the plugin manager
        manager = self.plugin.manager

        # in case the current container is apache
        # the service is considered to be active
        is_apache = manager.container == "apache"
        if is_apache:
            return True
        else:
            return False

    def get_handler_name(self):
        """
        Retrieves the handler name.

        :rtype: String
        :return: The handler name.
        """

        return HANDLER_NAME

    def get_handler_port(self):
        """
        Retrieves the handler port.

        :rtype: int
        :return: The handler port.
        """

        return HANDLER_PORT

    def get_handler_properties(self):
        """
        Retrieves the handler properties.

        :rtype: Dictionary
        :return: The handler properties.
        """

        return dict(
            handler_base_filename=HANDLER_BASE_FILENAME,
            handler_extension=HANDLER_EXTENSION,
        )

    def load_rest_service_plugin(self, rest_service_plugin):
        """
        Loads the REST service plugin, in the REST manager.

        :type rest_service_plugin: Plugin
        :param rest_service_plugin: The REST service plugin to be loaded.
        """

        # retrieves the REST service plugin id
        rest_service_plugin_id = rest_service_plugin.id

        # retrieves the REST service plugin routes and registers them
        # under the proper routes map setting then the plugin in the
        # proper identifier to instance resolution map
        routes_list = rest_service_plugin.get_routes()
        self.rest_service_routes_map[rest_service_plugin_id] = routes_list
        self.plugin_id_plugin_map[rest_service_plugin_id] = rest_service_plugin

        # updates the matching regex because the loading of the plugin
        # may have changed the global regex (new partial regex)
        self._update_matching_regex()

    def unload_rest_service_plugin(self, rest_service_plugin):
        """
        Unloads the REST service plugin, from the REST manager.

        :type rest_service_plugin: Plugin
        :param rest_service_plugin: The REST service plugin to be unloaded.
        """

        # retrieves the REST service plugin id
        rest_service_plugin_id = rest_service_plugin.id

        # deletes the route list associated with the plugin to be unloaded
        # and removed the identifier to instance resolution map
        del self.rest_service_routes_map[rest_service_plugin_id]
        del self.plugin_id_plugin_map[rest_service_plugin_id]

        # updates the matching regex because some of the regex expressions
        # may have been removed by the unload operation of the plugin
        self._update_matching_regex()

    def update_service_methods(self, updated_rpc_service_plugin=None):
        """
        Runs the update operation on the service methods meaning that
        there's the internal structures are updated, taking into account
        the newly registered service plugins.

        This method should be called whenever a new plugin is registered
        or whenever one is removed.

        The update may be partial in case the plugin with new methods is
        provided as argument.

        :type updated_rpc_service_plugin: Plugin
        :param updated_rpc_service_plugin: The plugin that is being registered
        and that should have it's methods registered.
        """

        # verifies if the the plugin that is going to be updated has been
        # provided if that's the case this is a partial update and the rpc
        # service plugins to be used are only the one provided
        if updated_rpc_service_plugin:
            updated_rpc_service_plugins = [updated_rpc_service_plugin]

        # otherwise it's a full update and the internal structure must be
        # cleared and re-constructed based on the current set of rpc service
        # plugins registered in the plugin (complete re-construction)
        else:
            self.service_methods = []
            self.service_methods_map = {}
            updated_rpc_service_plugins = self.plugin.rpc_service_plugins

        # iterates over the complete set of rpc service plugins that are going
        # to be used in the update to unpack their details and register them
        # in the current internal structures (for usage)
        for rpc_service_plugin in updated_rpc_service_plugins:
            # retrieves all the method and all the alias for the current rpc
            # service plugin in iteration, these values are going to be used
            # in the current plugin registration process
            available_rpc_methods = rpc_service_plugin.get_available_rpc_methods()
            available_rpc_methods_alias = rpc_service_plugin.get_rpc_methods_alias()

            # in case the plugin contains the rpc method metadata, must follow
            # the proper logic for "additional" rpc method registration
            if rpc_service_plugin.contains_metadata_key("rpc_method"):
                # retrieves the metadata values for the rpc method, these values
                # may contain extra methods that are going to be registered
                metadata_values = rpc_service_plugin.get_metadata_key("rpc_method")

                # iterates over all the metadata values, to register the complete
                # set of method associated with each metadata value
                for metadata_value in metadata_values:
                    # retrieves the method name and alias of the rpc method, these
                    # values are going to be used in method retrieval
                    method_name = metadata_value["method_name"]
                    alias = metadata_value["alias"]

                    # retrieves the method for the rpc method from the plugin instance
                    # and adds it to the list methods and to the alias map
                    method = getattr(rpc_service_plugin, method_name)
                    available_rpc_methods.append(method)
                    available_rpc_methods_alias[method] = alias

            # retrieves the list of all the available rpc methods as a string name
            # and then iterates over the complete set of alias to add also the alias
            # for the methods to this same list
            available_rpc_methods_string = [
                value.__name__ for value in available_rpc_methods
            ]
            for available_rpc_method_alias_key in available_rpc_methods_alias:
                available_rpc_methods_alias_string = available_rpc_methods_alias[
                    available_rpc_method_alias_key
                ]
                available_rpc_methods_string.extend(available_rpc_methods_alias_string)

            # extends the service methods list with the available rpc methods string
            # this is going to add the new names to the registry
            self.service_methods.extend(available_rpc_methods_string)

            # retrieves the service id and alias, these are the complete set of names
            # that may identify the service, and so constructs the list with both
            service_id = rpc_service_plugin.get_service_id()
            service_alias = rpc_service_plugin.get_service_alias()
            service_names = [service_id] + service_alias

            # iterates over all the possible service names an through all the method
            # names to create "all" the fully qualified names for the methods
            for service_name in service_names:
                for available_rpc_method_string in available_rpc_methods_string:
                    composite_available_rpc_method_string = (
                        service_name + "." + available_rpc_method_string
                    )
                    self.service_methods.append(composite_available_rpc_method_string)

            # iterates over all the available rpc methods to generate the service methods map
            # that are going to be used at runtime for resolution of the methods
            for available_rpc_method in available_rpc_methods:
                # sets both the list containing the service method names and
                # the basic names as empty lists, note that the basic names
                # list will not have the fully qualified names
                service_method_names = []
                service_method_basic_names = []

                # starts the population of the lists with the basic method
                # names for the current rpc method in registration
                service_method_names.append(available_rpc_method.__name__)
                service_method_basic_names.append(available_rpc_method.__name__)

                # adds the complete set of alias at each of the lists, this
                # alias may be used at runtime as an alternate name for the method
                alias_service_method_names = [
                    value for value in available_rpc_methods_alias[available_rpc_method]
                ]
                service_method_names.extend(alias_service_method_names)
                service_method_basic_names.extend(alias_service_method_names)

                # iterates over each of the service names to register the fully qualified
                # name of the method (complex name) under the "names" list
                for service_name in service_names:
                    for service_method_basic_name in service_method_basic_names:
                        service_method_complex_name = (
                            service_name + "." + service_method_basic_name
                        )
                        service_method_names.append(service_method_complex_name)

                # registers the method for the complete set of (complex) method names
                # under the proper service methods map, that is going to be used at runtime
                for service_method_name in service_method_names:
                    self.service_methods_map[service_method_name] = available_rpc_method

    def translate_request(self, data):
        """
        Translates the given encoded data data into a python request.

        :type data: String
        :param data: The encoded data to be translated into a python request.
        :rtype: Any
        :return: The translated python request.
        """

        return data

    def translate_result(self, result, encoder_name=None):
        """
        Translates the given python result into the encoding defined.

        This method will try to find the correct encoder according to
        the requested name failing with an exception in case no REST
        encoder plugin is loaded for the requested naming.

        :type result: Any
        :param result: The python result to be translated into encoded data.
        :type method_name: String
        :param method_name: The name of the encoder to be used.
        :rtype: Tuple
        :return: The content type and the translated data.
        """

        # retrieves the REST encoder plugins
        rest_encoder_plugins = self.plugin.rest_encoder_plugins

        # in case no encoder name is defined the default result is
        # returned as a plain string of the provided result
        if not encoder_name:
            return "text/plain", str(result)

        # iterates over all the complete set of REST encoder plugins
        # trying to find the encoder for the requested name
        for rest_encoder_plugin in rest_encoder_plugins:
            # verifies if the current REST encoder is the valid one and in
            # case it's not skips the current loop, not found
            is_valid = rest_encoder_plugin.get_encoder_name() == encoder_name
            if not is_valid:
                continue

            # retries the content type that is going to be returned from
            # the REST encoder plugin and then runs the encoding process
            # returning then a tuple containing both the content type and
            # the result data for the request that is being processed
            content_type = rest_encoder_plugin.get_content_type()
            result_encoded = rest_encoder_plugin.encode_value(result)
            return content_type, result_encoded

        # raises the invalid encoder exception because no valid encoder
        # has been found for the requested name
        raise exceptions.InvalidEncoder("the " + encoder_name + " encoder is invalid")

    def clear_sessions(self):
        """
        Removes all the sessions from the current internal
        structures, this is equivalent to the invalidation
        of all the sessions in the REST manager.
        """

        self.session_c.clear()

    def get_session(self, session_id):
        """
        Retrieves the session with the given session id
        from the underlying registry that stores the various
        session in secondary/main memory.

        :type session_id: String
        :param session_id: The id of the session to retrieve.
        :rtype: RESTSession
        :return: The session that has been loaded from memory
        or an invalid value in case no session was found
        """

        return self.session_c.get_s(session_id)

    def _update_matching_regex(self):
        """
        Updates the matching regex, reconstructing the current
        matching regex using the currently registered routes.

        Note that the master regular expression is split into
        various regex in order to circumvent the python limitation
        on the maximum number of groups in regex.

        This is an expensive operation and should be used carefully
        to avoid unwanted resources consumption.

        Any change in the routes map should trigger an update on the
        master matching regex so that it keeps updated.
        """

        # starts the matching regex value buffer
        matching_regex_value_buffer = colony.StringBuffer()

        # clears the matching regex list and map, because they
        # are going to be re-created as part of the method
        self.matching_regex_list = []
        self.matching_regex_base_values_map.clear()

        # starts the various values that define the state of the iteration
        # cycle that will be used to created the matching regex
        is_first_plugin = True
        index = 0
        current_base_value = 0

        # iterates over all the items in the REST service routes map in
        # order to populate and create the matching regex
        for rest_service_plugin_id, routes_list in colony.legacy.items(
            self.rest_service_routes_map
        ):
            # in case it's the first plugin to be used in
            # the creation of the matching regex unset the flag
            # otherwise adds the "or" character to the buffer
            if is_first_plugin:
                is_first_plugin = False
            else:
                matching_regex_value_buffer.write("|")

            # adds the group part of the regex to the matching regex value buffer
            matching_regex_value_buffer.write("(")

            # sets the is first flag
            is_first = True

            # iterates over all the routes in the routes list adding them
            # to the group as a set of "or" based operations
            for route in routes_list:
                # in case it's the first route updates the flag otherwise
                # writes the "or" operator to the buffer
                if is_first:
                    is_first = False
                else:
                    matching_regex_value_buffer.write("|")

                # adds the route to the matching regex value buffer
                matching_regex_value_buffer.write(route)

            # closes the matching regex value group
            matching_regex_value_buffer.write(")")

            # sets the REST service plugin id in the regex index
            # plugin id map, so that the reverse resolution may be used
            self.regex_index_plugin_id_map[index] = rest_service_plugin_id

            # increments the index indicating that one more regular
            # expression group has been added to the master regex
            index += 1

            # in case the current index is in the limit of the python
            # regex compilation, must split the regex as a new one
            if index % REGEX_COMPILATION_LIMIT == 0:
                # retrieves the matching regex value from the matching
                # regex value buffer then compiles it adding it to the
                # list of matching regex (for latter usage)
                matching_regex_value = matching_regex_value_buffer.get_value()
                matching_regex = re.compile(matching_regex_value)
                self.matching_regex_list.append(matching_regex)

                # sets the base value in matching regex base values map
                # so that it may be used latter for reverse loading
                self.matching_regex_base_values_map[matching_regex] = current_base_value

                # resets the matching regex value buffer, so that it starts
                # to be populated once more with new values
                matching_regex_value_buffer.reset()

                # re-sets the current base value as restores the is first
                # flag value to the original value
                current_base_value = index
                is_first = True

        # retrieves the matching regex value from the matching
        # regex value buffer, compiles it and adds the (new)
        # matching regex to the matching regex list and map
        matching_regex_value = matching_regex_value_buffer.get_value()
        matching_regex = re.compile(matching_regex_value)
        self.matching_regex_list.append(matching_regex)
        self.matching_regex_base_values_map[matching_regex] = current_base_value


class RESTRequest(object):
    """
    The REST request class, responsible for the representation
    of a request coming through the REST layer system.

    This class should also be able to provide method for the
    interaction with the output stream to be returned.
    """

    rest = None
    """ The reference to the owner REST system object
    used to access utility functions """

    request = None
    """ The associated request, may be used for operation
    propagation to the lower layer (encapsulation) """

    flushed = False
    """ If the request has already been flushed to the lower
    layer, meaning that data has already been sent to the
    underlying stream """

    redirected = False
    """ Flags that controls if the current (REST) request has
    been redirected, meaning that a proper code has been set
    and a location value has been defined (as expected) """

    resource_name = None
    """ The resource name, considered to be the "driver" for the
    proper REST plugin handler (eg: mvc) """

    path_list = None
    """ The path list, considered to be the remainder of the
    provided path without the resource name, this value is
    going to be provided to the "target" REST handler, through
    the REST request object """

    encoder_name = None
    """ The encoder name, as the name of the encoder that is
    going to be used in the handling of the request """

    content_type = None
    """ The type of the content that is going to be returned
    as part of this request """

    result_translated = None
    """ The translated result as a data string of contents that
    are going to be returned as part of the result for request """

    force_ssl = False
    """ If the SSL verification must be performed as default for
    the current request (extra pre handling operation) """

    rest_encoder_plugins = []
    """ The REST encoder plugins that are going to be used
    in the translation process of the request workflow """

    rest_encoder_plugins_map = []
    """ The REST encoder plugins map that contains the various
    "translation" plugins associated with their "names" """

    parameters_map = {}
    """ The parameters map, used to store temporary data, this
    is considered a legacy item an should not be used anymore """

    _session = None
    """ The associated session object, should always be access
    indirectly through the proper accessor method, this is a
    private object and should be used with proper care """

    _updated = False
    """ The flag that controls if the update (session) operation
    that loads the session from the currently available structures
    in the request has been already run for the request, this flag
    avoid the multiple unnecessary retries for loading the session """

    _generation_time = None
    """ The original time of generation of the REST request
    measured as seconds since the epoch """

    _generation_clock = None
    """ The original time of generation of the REST request
    measured as seconds since the start of the system process """

    def __init__(self, rest, request):
        """
        Constructor of the class.

        :type rest: REST
        :param rest: The REST manager that should control the handling
        workflow for the request to be created (owner).
        :type request: Request
        :param request: The associated request, should be compatible
        with the expected request interface (defined properly).
        """

        self.rest = rest
        self.request = request

        self.rest_encoder_plugins = []
        self.rest_encoder_plugins_map = {}
        self.parameters_map = {}

        self.force_ssl = rest.force_ssl

        # updates the generation time value with the current
        # time (useful for generation time) also updates the
        # clock value (useful for benchmarking)
        self._generation_time = time.time()
        if hasattr(time, "clock"):
            self._generation_clock = time.clock()
        elif hasattr(time, "process_time"):
            self._generation_clock = time.process_time()

    @property
    def session(self):
        return self.ensure_session()

    def pre_handle(self):
        self._sslify()
        colony.notify_g("request.begin", self)

    def post_handle(self):
        colony.notify_g("request.end", self)

    def except_handle(self, exception):
        colony.notify_g("request.end", self, exception)

    def start_session(
        self, force=False, session_id=None, timeout=None, maximum_timeout=None
    ):
        """
        Starts the session for the given session id,
        or generates a new session id.
        In case the session id is not provided a new
        session id is generated in a secure manner.

        :type force: bool
        :param force: If the session should be created if a session
        is already selected.
        :type session_id: String
        :param session_id: The session id to be used.
        :type timeout: float
        :param timeout: The timeout to be used in the session.
        :type maximum_timeout: float
        :param maximum_timeout: The maximum timeout to be used in the session.
        :rtype: RESTSession
        :return: The session that has just be started/created or
        the already created session in case no "force" is required.
        """

        # in case a session exists and force flag is disabled
        # avoids creation (provides duplicate creation blocking)
        # must return immediately
        if self._session and not force:
            return self._session

        # in case no session ID is defined, must generate a new
        # one using a secure algorithm for it (avoid corruption)
        if session_id == None:
            # retrieves the random plugin and uses it to generate
            # a new random based session identifier to be used
            random_plugin = self.rest.plugin.random_plugin
            session_id = random_plugin.generate_random_md5_string()

        # "calculates" the basic timeout and maximum timeout values
        # in case they have not been provided, these values are going
        # to be calculated using configuration variables or static
        # "hardcoded" values otherwise
        if timeout == None:
            timeout = colony.conf("SESSION_TIMEOUT", DEFAULT_TIMEOUT, cast=int)
        if maximum_timeout == None:
            factor = colony.conf("SESSION_FACTOR", None, cast=int)
            maximum_timeout = colony.conf(
                "SESSION_MAX_TIMEOUT", DEFAULT_MAXIMUM_TIMEOUT, cast=int
            )
            if factor:
                maximum_timeout = timeout * factor

        # creates a new REST session and sets
        # it as the current session (uses the timeout information)
        self._session = self.rest.session_c.new(
            session_id, timeout=timeout, maximum_timeout=maximum_timeout
        )

        # retrieves the host name value
        domain = self._get_domain()

        # checks if the current request is secure, in case
        # it is the session start must be encrypted and only
        # used in secure channels (the cookie must be set accordingly)
        is_secure = self.request.is_secure()

        # starts the session with the defined domain and then
        # returns the same session as the created session
        self._session.start(domain, secure=is_secure)
        return self._session

    def stop_session(self):
        """
        Stops the current session, this operation should clear
        the current session and remove it from the current context.

        Note that the session will become unset in the current
        request after this method is called (invalidation)
        """

        # in case no session is defined, creates a new empty
        # session that is going to be used for the operation
        if not self._session:
            self._session = self.session_c()

        # retrieves the domain value and uses it in the stop
        # operation of the currently defined session
        domain = self._get_domain()
        self._session.stop(domain)

        # unsets the current session for the request as it
        # will no longer be used for any other operation
        self._session = None

    def clear_sessions(self):
        """
        Removes all the sessions from the REST manager internal
        structures, this is equivalent to the invalidation
        of all the sessions in the REST manager.
        """

        # clears the session related structures, removing all
        # the sessions from the REST manager and then invalidate
        # the current session
        self.rest.clear_sessions()
        self._session = None

    def update_session(self):
        """
        Updates the current session from request's state.
        This method tries to "load" the session associated
        with the current request.
        The updating of the session will be archived using
        a set of predefined techniques.
        """

        # verifies if the flag that controls the execution of
        # the session updating operation is set and if that's
        # the case skips the current execution logic
        if self._updated:
            return

        try:
            # updates the session using the attribute method
            # this strategy goes through the especially designated
            # session id attribute to load the session
            self._update_session_attribute()

            # updates the session using the cookie method, this
            # strategy loads the cookie from the session id attribute
            # defined in the cookie header
            self._update_session_cookie()
        finally:
            # sets the updated flag, meaning that at least one
            # execution of the update session operation has been
            # performed and that no more session update should run
            self._updated = True

    def touch(self):
        """
        Touches the internal session, updating the expire
        time with the timeout value.
        """

        # in case the session is defined updates the
        # expire time according to the timeout and
        # the current time (extending it's life)
        if self._session:
            self._session.update_expire_time()

    def touch_date(self, secure_delta=DEFAULT_TOUCH_SECURE_DELTA):
        """
        Touches the last modified timestamp value, setting it
        to the current date information including a "small"
        security oriented delta value to avoid browser problems.

        :type secure_delta: float
        :param secure_delta: The delta value to be removed from the
        current time value to avoid browser problems
        """

        # updates the last modified timestamp value with the current
        # time value reduced by the secure delta value
        self.request.last_modified_timestamp = time.time() - secure_delta

    def update_timeout(self, timeout, maximum_timeout=None):
        """
        Updates the session timeout (and maximum timeout) values
        so that the session may be extended or shortened.

        This method provides extra security tools for session
        timing control.

        :type timeout: float
        :param timeout: The timeout value to be used as the "new"
        timeout of the session.
        :type maximum_timeout: float
        :param maximum_timeout: The maximum timeout value to be
        used as the "new" maximum timeout of the session.
        """

        # in case no session is defined must return immediately
        # not possible to change timeout in case no session is
        # currently defined
        if not self._session:
            return

        # sets the maximum timeout value in case is not currently
        # set as the triple value of the timeout
        maximum_timeout = maximum_timeout or timeout * 3

        # updates the session timeout and maximum timeout values
        # and then generates the expire time from the current
        # time and the given timeout and maximum timeout
        self._session.timeout = timeout
        self._session.maximum_timeout = maximum_timeout
        self._session._generate_expire_time(timeout, maximum_timeout)

    def read(self):
        """
        Reads the contents of the request associated with this
        REST request, this operation may take some performance
        impact as the complete data is stored in memory.

        :rtype: String
        :return: The complete data contents of the request associated
        with the current REST request.
        """

        return self.request.read()

    def write(self, data):
        """
        Writes the provided chunk data to the underlying request
        structures. The data is not immediately flushed to the
        client side.

        :type data: String
        :param data: The data to be written to the underlying
        request structures.
        """

        return self.request.write(data)

    def process(self):
        """
        Processes the underlying request object, this should
        start the flushing of the data to the client peer.

        Use this method with care as it may corrupt the request
        life-cycle and create unexpected issues in the server.
        """

        # retrieves the request elements, the service handler and the
        # service connection to be used in the processing then uses
        # them to process the request (send request to client)
        service = self.request.get_service()
        service_connection = self.request.get_service_connection()
        service.process_request(self.request, service_connection)

    def parse_post(self):
        """
        Parses the post message using the default,
        parses and the default encoding.
        """

        # parses the post attributes
        self.request.parse_post_attributes()

    def is_get(self):
        """
        Tests the request to check if it is of type
        get method.

        :rtype: bool
        :return: If the request method is of type get.
        """

        # in case the operation is of type get must return
        # valid otherwise returns false (default validation)
        if self.request.operation_type == "GET":
            return True
        else:
            return False

    def is_post(self):
        """
        Tests the request to check if it is of type
        post method.

        :rtype: bool
        :return: If the request method is of type post.
        """

        # in case the operation is of type post must return
        # valid otherwise returns false (default validation)
        if self.request.operation_type == "POST":
            return True
        else:
            return False

    def is_debug(self, minimum_level=6):
        """
        In case the request should be set in debug mode.
        Maximum verbosity, in actions like exception handling.

        :type minimum_level: int
        :param minimum_level: The minimum level to be used for verbosity.
        """

        # retrieves the REST plugin
        rest_plugin = self.rest.plugin

        # retrieves the resources manager plugin
        resources_manager_plugin = rest_plugin.resources_manager_plugin

        # retrieves the debug level
        debug_level = resources_manager_plugin.get_resource("system.debug.level")

        # in case the debug level does meet the required
        # level returns valid otherwise return not valid
        if debug_level and debug_level.data >= minimum_level:
            return True
        else:
            return False

    def is_flushed(self):
        """
        Checks if the current REST request has already been flushed
        meaning that the data has already been sent to the output stream.

        In case the data has been already flushed, care should be taken
        to avoid any inconsistent state (double data flush).

        :rtype: bool
        :return: If the current REST request has already been flushed and
        the data sent to the output stream.
        """

        return self.flushed

    def is_redirected(self):
        """
        Verifies if the current REST request represented a response
        that is a redirect (to other location).

        Only normal (through interface) redirect operations will be
        detected, meaning that direct changes to headers and status
        codes may not be detect thought this call.

        :rtype: bool
        :return: If the current request represents a redirect based
        response, and not a typical payload/data one.
        """

        return self.redirected

    def is_secure(self):
        """
        Checks if the current request is secure, meaning it's running
        under HTTPS (SSL/TLS).

        Relies on the underlying request object to provide the necessary
        information, as only it knows the connection details.

        :rtype: bool
        :return: If the current request is secure.
        """

        return self.request.is_secure() if hasattr(self.request, "is_secure") else False

    def flush(self):
        """
        Flushes the REST request buffer, this operation should
        generate all the required information (partial generation)
        and send it to the underlying request object.

        This is a potentially costy operation so it should be called
        with care (and not very often).
        """

        # in case there is a session available, must try to update the
        # cookie associated information in the response
        if self._session:
            # "touches" the REST request updating it's internal timing
            # structures, note that this operation is mandatory in order
            # to properly extend the current session's lifetime
            self._session.update_expire_time()

            # runs the flush operation in the currently associated session
            # so that the complete data is store in the data source and may
            # be accessed in further/future requests
            self._session.flush()

            # retrieves the session cookie, this is a structure
            # that represents the cookie allowing some manage
            session_cookie = self._session.get_cookie()

            # in case there is a session cookie and the
            # the request is set to allow setting of cookies
            # (provides extra security on single domain access)
            if session_cookie and self.request.allow_cookies:
                # serializes the session cookie into the appropriate
                # representation to be set
                serialized_session_cookie = session_cookie.serialize()

                # sets the session id in the cookie and then invalidates
                # it so that no extra cookies are set
                self.request.append_header("Set-Cookie", serialized_session_cookie)
                self._session.set_cookie(None)

        # in case the current result translated is an invalid value it
        # must be "defaulted" as an empty string (would create issues)
        if self.result_translated == None:
            self.result_translated = str()

        # sets the content type for the request, this should
        # be able to asset the correct content type in the
        # target request object (may be re-used many times)
        self.request.content_type = self.content_type

        # writes the result translated and flushes the
        # request, sending the output to the client
        self.request.write(self.result_translated)
        self.request.flush()

        # updates the flushed flag so that any consumer object
        # is able to identify if contents have already been flushed
        self.flushed = True

    def redirect(
        self, target_path, status_code=302, quote=True, keep=False, attributes_map=None
    ):
        """
        Redirects the request logically, so it becomes readable
        as a new resource. This redirection process uses the
        standard HTTP process for redirection.

        An optional attributes map may be used to use
        URL parameters in the redirect.

        :type target_path: String
        :param target_path: The target path of the redirection.
        :type status_code: int
        :param status_code: The status code to be used.
        :type quote: bool
        :param quote: If the target path should be quoted.
        :type keep: bool
        :param keep: If the attributes map from the current request
        should be propagated (as get parameters) to the redirection
        action that is going to be triggered.
        :type attributes_map: Dictionary
        :param attributes_map: Map containing the series of
        attributes to be sent over the target path in the
        redirect URL.
        """

        # in case no attributes map is passed uses the current request's
        # attribute map, by default the attributes map is re-used for the
        # redirect operation (no side effects should occur)
        base_map = self.request.attributes_map if keep else {}
        attributes_map = attributes_map or base_map

        # quotes the target path according to the URL quoting schema
        # in case the quote flat is set
        target_path_quoted = quote and colony.quote(target_path, "/") or target_path

        # creates the final target path using the attributes
        # map in case they are present (by appending them to
        # the target path) otherwise (in case no attributes map
        # is present) the target path is used
        target_path_quoted = (
            attributes_map
            and target_path_quoted + "?" + colony.url_encode(attributes_map)
            or target_path_quoted
        )

        # checks if the current request is "marked" as asynchronous, for
        # such cases a special redirection process is applies to avoid the
        # typical problems with automated redirection using "ajax"
        is_async = True if self.request.get_header("X-Async") else False
        is_async = True if self.get_attribute("async") else is_async
        if is_async:
            status_code = 280

        # sets the status code, that was defined as the argument
        # this status code should represent a redirect
        self.request.status_code = status_code

        # sets the location header (using the quoted target path)
        self.request.set_header("Location", target_path_quoted)

        # sets the redirected flag so that any external call to the
        # request is able to determine that it represents a proper
        # redirection operation asn not a "normal" response
        self.redirected = True

    def execute_background(self, callable, retries=0, timeout=0.0, timestamp=None):
        """
        Executes the given callable object in a background
        thread.
        This method is useful for avoid blocking the request
        handling method in non critic tasks.

        :type callable: Callable
        :param callable: The callable to be called in background.
        :type retries: int
        :param retries: The number of times to retry executing the
        callable in case exception is raised.
        :type timeout: float
        :param timeout: The time to be set in between calls of the
        callable, used together with the retry value.
        :type timestamp: float
        :param timestamp: The unix second based timestamp for the
        first execution of the callable.
        """

        self.request.execute_background(
            callable, retries=retries, timeout=timeout, timestamp=timestamp
        )

    def allow_cookies(self):
        """
        Allows the setting of cookies through the typical HTTP
        header technique.

        This technique may prove to be not required for simple
        non interactive user agents.
        """

        self.request.allow_cookies()

    def deny_cookies(self):
        """
        Denies the setting of cookies through the typical HTTP
        header technique.

        This technique may prove to be not required for simple
        non interactive user agents.
        """

        self.request.deny_cookies()

    def get_header(self, header_name):
        """
        Retrieves an header value of the request, or none if no
        header is defined for the given header name.

        :type header_name: String
        :param header_name: The name of the header to be retrieved.
        :rtype: Object
        :return: The value of the request header.
        """

        return self.request.get_header(header_name)

    def get_headers(self):
        """
        Retrieves a dictionary containing all the headers
        of the request.

        :rtype: Dictionary
        :return: A dictionary with all the request headers.
        """

        return self.request.get_headers()

    def set_header(self, header_name, header_value):
        """
        Set a response header value on the request, this will
        set a value for the output headers.

        :type header_name: String
        :param header_name: The name of the header to be set.
        :type header_value: Object
        :param header_value: The value of the header to be sent
        in the response.
        """

        self.request.set_header(header_name, header_value)

    def set_max_age(self, max_age):
        """
        Sets the max age attribute to be used by the cache
        infra-structure on the client side.

        :type max_age: int
        :param max_age: The maximum age in seconds for the
        returned value to be cached in the client side.
        """

        self.request.set_max_age(max_age)

    def get_attributes_list(self):
        """
        Retrieves the list of available attribute names.

        :rtype: List
        :return: The list of available attribute names.
        """

        return self.request.get_attributes_list()

    def get_attribute(self, attribute_name, default=None):
        """
        Retrieves the attribute for the given attribute name.

        :type attribute_name: String
        :param attribute_name: The name of the attribute to retrieve.
        :type default: Object
        :param default: The default value to be returned in
        case no attribute has been found in the request.
        :rtype: Object
        :return: The value of the retrieved attribute.
        """

        return self.request.get_attribute(attribute_name, default)

    def set_attribute(self, attribute_name, attribute_value):
        """
        Sets the attribute with the given name with the given
        value.

        :type attribute_name: String
        :param attribute_name: The name of the attribute to set.
        :type attribute_value: Object
        :param attribute_value: The value to set the attribute.
        """

        self.request.set_attribute(attribute_name, attribute_value)

    def get_parameter(self, parameter_name):
        """
        Retrieves the parameter for the given parameter name.

        This parameter should be used to compute temporary
        data (not for long term storage).

        :type parameter_name: String
        :param parameter_name: The name of the parameter to retrieve.
        :rtype: Object
        :return: The value of the retrieved parameter.
        """

        return self.parameters_map.get(parameter_name, None)

    def set_parameter(self, parameter_name, parameter_value):
        """
        Sets the parameter with the given name with the given
        value.

        This parameter should be used to compute temporary
        data (not for long term storage).

        :type parameter_name: String
        :param parameter_name: The name of the parameter to set.
        :type parameter_value: Object
        :param parameter_value: The value to set the parameter.
        """

        self.parameters_map[parameter_name] = parameter_value

    def get_session_attributes_map(self):
        """
        Retrieves the session attributes map.
        In case the session is not defined the default (empty)
        attributes map is returned.

        :rtype: Dictionary
        :return: The session attributes map.
        """

        # retrieves the session attributes map in case the session
        # is defined otherwise retrieves the default map, then returns
        # the session attributes map to the caller method (for usage)
        session_attributes_map = self.session.attributes_map if self.session else {}
        return session_attributes_map

    def get_plugin_manager(self):
        """
        Retrieves the plugin manager for the context
        of the REST request.

        :rtype: PluginManager
        :return: The plugin manager for the context
        of the REST request.
        """

        # retrieves the REST plugin and then
        # uses it to retrieve the plugin manager
        rest_plugin = self.rest.plugin
        plugin_manager = rest_plugin.manager

        # retrieves the plugin manager for the current context
        return plugin_manager

    def get_server_software(self):
        """
        Retrieves the server software for the current request.

        :rtype: String
        :return: The server software for the current request.
        """

        return self.request.get_server_software()

    def get_request(self):
        """
        Retrieves the associated request.

        :rtype: Request
        :return: The associated request.
        """

        return self.request

    def set_request(self, request):
        """
        Sets the associated request.

        :type request: Request
        :param request: The associated request.
        """

        self.request = request

    def get_s(self, name, default=None, unset=False):
        """
        Retrieves the value of the session attribute with the
        provided name. The session that is going to be used is
        the one currently associated/loaded to the request.

        An optional parameter may unset the variable afterwards
        if that's required.

        :type name: String
        :param name: The name of the session attribute that is
        going to be retrieved.
        :type default: Object
        :param default: The default value to be returned in case no
        session is found or no value is retrieved from the currently
        set session (fallback value).
        :type unset: bool
        :param unset: If the session attribute should be unset
        or removed from the session after the retrieval.
        :rtype: Object
        :return: The value (as an object) for the requested session
        attribute according to the provided name.
        """

        session = self.get_session()
        if not session:
            return default
        value = session.get_attribute(name, default=default)
        if unset:
            session.unset_attribute(name)
        return value

    def set_s(self, name, value):
        """
        Sets a session attribute with the provided name with
        the value that is given.

        This method is provided as a shortcut to quickly access
        the session associated with the request.

        :type name: String
        :param name: The name that is going to be given to the
        session parameter to be set.
        :type value: Object
        :param value: The value to be set in the target session
        attribute to be changed/created.
        """

        session = self.get_session()
        if not session:
            session = self.start_session()
        session.set_attribute(name, value)

    def unset_s(self, name):
        """
        Unsets the session attribute so that it becomes no longer
        accessible from a session point of view.

        :type name: String
        :param name: The name of the session attribute that is going
        to be unset from session and become unavailable.
        """

        session = self.get_session()
        if not session:
            return
        session.unset_attribute(name)

    def ensure_session(self):
        """
        Ensures that the session is loaded from the current request,
        note that in case no session information is available or
        the information is invalid no session will be set.

        This method should be used as a way to provide lazy access
        to the session (session is only loaded when required), to be
        able to minimize the resources used for loading session.

        :rtype: Session
        :return: The session that was "loaded" from the current request
        or an invalid/unset value in case no session was loaded.
        """

        if self._session:
            return self._session
        try:
            self.update_session()
        except Exception:
            self._session = None
        return self._session

    def get_session(self, block=True):
        """
        Retrieves the associated session using the proper
        locking mechanisms (secure way).

        :type block: bool
        :param block: If the lock should be used while
        accessing the session.
        :rtype: RESTSession
        :return: The associated session.
        """

        # makes sure that the session attribute is
        # loaded from the current request, note that
        # the session may be unset in case it was not
        # possible to load it from the request
        self.ensure_session()

        # in case the session is not set or the
        # block (lock) flag is not set the
        # session may be returned immediately
        if not self._session or not block:
            # returns the session immediately,
            # no need to run through blocking
            return self._session

        # locks the current session to avoid
        # any erroneous modification
        self._session.lock()

        try:
            # saves the current session into
            # a local variable for "safe" return
            session = self._session
        finally:
            # releases the session lock allowing
            # usage by other thread
            self._session.release()

        # returns the "just" retrieved session
        # in a safe manner (run through lock)
        return session

    def set_session(self, session):
        """
        Sets the associated session.

        :type session: RESTSession
        :param session: The associated session.
        """

        self._session = session

    def lock_session(self):
        """
        Locks the session so that any subsequent access to
        the underlying logic will block the call.
        """

        # in case no session is defined the control
        # returns immediately to the caller
        if not self.session:
            return

        # runs the lock operation on the session object
        # blocking any future accesses to the session
        self.session.lock()

    def release_session(self):
        """
        Releases the lock for the access to the session, any
        subsequent access to the session will be "allowed".
        """

        # in case no session is defined the control
        # returns immediately to the caller
        if not self.session:
            return

        # runs the release operation on the session object
        # allowing any future accesses to the session
        self.session.release()

    def reset_session(self):
        """
        Resets the session present in the current REST request,
        to reset the session is to unset it from the REST request.

        This method is useful for situation where a new session
        context is required or one is meant to be created always.
        """

        # "saves" the session into a temporary
        # attribute so that the session may
        # be removed from the current request
        session = self.session

        # locks the current session to avoid
        # any erroneous modification
        session.lock()

        try:
            # resets the session in the current
            # REST request (removes it from request)
            self.session = None
        finally:
            # releases the session lock allowing
            # usage by other thread
            session.release()

    def get_method(self):
        """
        Retrieves the HTTP verb/method for the current request,
        this value is stored and the operation type value of the
        original/underlying request object.

        :rtype: String
        :return: The normalized HTTP verb/method for the request.
        """

        return self.request.operation_type

    def get_path(self):
        """
        Retrieves the path component of the URI/URL by gathering
        the original path of the request and removing any extra
        get based arguments from it.

        :rtype: String
        :return: The (original) path of the request as a canonical
        version of the URI/URL.
        """

        return self.request.original_path.split("?", 1)[0]

    def get_type(self):
        """
        Retrieves the content type for the current REST request
        using the associated header and processing it.

        :rtype: String
        :return: The content type value (base value) for the
        current request.
        """

        # retrieves the content type header from the current REST request
        # the treats it in case it's a valid content type and returns it
        # to the caller method
        content_type = self.get_header("Content-Type")
        content_type = content_type and content_type.split(";")[0].strip() or None
        return content_type

    def get_resource_name(self):
        """
        Retrieves the resource name.

        :rtype: String
        :return: The resource name.
        """

        return self.resource_name

    def set_resource_name(self, resource_name):
        """
        Sets the resource name.

        :type resource_name: String
        :param resource_name: The resource name.
        """

        self.resource_name = resource_name

    def get_path_list(self):
        """
        Retrieves the path list.

        :rtype: List
        :return: The path list.
        """

        return self.path_list

    def set_path_list(self, path_list):
        """
        Sets the path list.

        :type path_list: String
        :param path_list: The path list.
        """

        self.path_list = path_list

    def get_encoder_name(self):
        """
        Retrieves the encoder name.

        :rtype: String
        :return: The encoder name.
        """

        return self.encoder_name

    def set_encoder_name(self, encoder_name):
        """
        Sets the encoder name.

        :type encoder_name: String
        :param encoder_name: The encoder name.
        """

        self.encoder_name = encoder_name

    def get_content_type(self):
        """
        Retrieves the content type.

        :rtype: String
        :return: The content type.
        """

        return self.content_type

    def set_content_type(self, content_type, flush=False):
        """
        Sets the content type, in case the flush
        flag is set the content type is immediately
        set on the current target request.

        :type content_type: String
        :param content_type: The content type.
        :type flush: bool
        :param flush: If the content type should be
        immediately set on the target request object
        (underlying layer of abstraction).
        """

        self.content_type = content_type
        if flush:
            self.request.content_type = content_type

    def get_result_translated(self):
        """
        Retrieves the result translated.

        :rtype: String
        :return: The result translated.
        """

        return self.result_translated

    def set_result_translated(self, result_translated):
        """
        Sets the result translated.

        :type result_translated: String
        :param result_translated: The result translated.
        """

        self.result_translated = result_translated

    def get_rest_encoder_plugins(self):
        """
        Retrieves the REST encoder plugins.

        :rtype: List
        :return: The REST encoder plugins.
        """

        return self.rest_encoder_plugins

    def set_rest_encoder_plugins(self, rest_encoder_plugins):
        """
        Sets the REST encoder plugins.

        :type rest_encoder_plugins: List
        :param rest_encoder_plugins: The REST encoder plugins.
        """

        self.rest_encoder_plugins = rest_encoder_plugins

    def get_rest_encoder_plugins_map(self):
        """
        Retrieves the REST encoder plugins map.

        :rtype: Dictionary
        :return: The REST encoder plugins map.
        """

        return self.set_rest_encoder_plugins_map

    def set_rest_encoder_plugins_map(self, set_rest_encoder_plugins_map):
        """
        Sets the REST encoder plugins.

        :type set_rest_encoder_plugins_map: Dictionary
        :param set_rest_encoder_plugins_map: The REST encoder plugins map.
        """

        self.set_rest_encoder_plugins_map = set_rest_encoder_plugins_map

    def get_status_code(self):
        """
        Retrieves the status code.

        :rtype: int
        :return: The status code.
        """

        return self.request.status_code

    def set_status_code(self, status_code):
        """
        Sets the status code.

        :type status_code: int
        :param status_code: The status code.
        """

        self.request.status_code = status_code

    def set_delayed(self, value):
        """
        Sets the request as delayed, this should avoid automatic
        processing of the request (response sending).

        If the delayed mode is set an additional call to the
        process method is required to flush the data to the
        client side.

        :type value: bool
        :param value: The boolean value for the setting of
        the delayed mode flag.
        """

        self.request.delayed = value

    def get_encoding(self):
        """
        Retrieves the (character) encoding that is going to be used
        in the output stream associated with the request.

        The return value should be gathered from the underlying
        request interface.

        :rtype: String
        :return: The name of the encoding that is going to be used
        by the output stream.
        """

        return self.request.content_type_charset

    def get_service(self):
        """
        Retrieves the reference to the service responsible for
        the handling of the current request (owner).

        :rtype: Service
        :return: The service responsible for the handling of
        the current request.
        """

        return self.request.get_service()

    def get_service_connection(self):
        """
        Retrieves the reference to the service connection
        associated with the handling of the request.

        :rtype: ServiceConnection
        :return: The reference to the service connection
        associated with the handling of the request.
        """

        return self.request.get_service_connection()

    def get_connection_address(self, resolve=True, cleanup=True):
        """
        Retrieves the connection address for the current request, this is
        the address of the client that is connected to the server and is
        sending the request.

        :rtype: Tuple
        :return: The connection address for the current request, which is a tuple
        containing the IP address and the TCP port of the client.
        """

        address, port = self.request.get_connection_address()

        if resolve:
            address = self.get_header("X-Forwarded-For") or address
            address = self.get_header("X-Client-IP") or address
            address = self.get_header("X-Real-IP") or address
            address = address.split(",", 1)[0].strip() if address else address

        if cleanup and address and address.startswith("::ffff:"):
            address = address[7:]

        if cleanup and address:
            resolved = False
            if ipaddress:
                try:
                    addr = ipaddress.ip_address(address)
                    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
                        address = str(addr.ipv4_mapped)
                    resolved = True
                except (ValueError, TypeError):
                    pass
            if not resolved:
                parts = address.lower().strip().split(":")
                if len(parts) == 8 and parts[:5] == ["0000"] * 5 and parts[5] == "ffff":
                    address = "%d.%d.%d.%d" % (
                        int(parts[6][:2], 16),
                        int(parts[6][2:], 16),
                        int(parts[7][:2], 16),
                        int(parts[7][2:], 16),
                    )

        return (address, port)

    def get_address(self, resolve=True, cleanup=True):
        """
        Retrieves the (IP) address of the service connection
        associated with the REST request.

        :type resolve: bool
        :param resolve: If the method should try to resolve the
        real client IP address (proxy resolution).
        :type cleanup: bool
        :param cleanup: If the method should clean up the IP address
        removing any IPv6 prefix (like ::ffff: for IPv4-mapped addresses).
        :rtype: String
        :return: The (IP) address of the service connection.
        """

        return self.get_connection_address(resolve=resolve, cleanup=cleanup)[0]

    def get_port(self):
        """
        Retrieves the (TCP) port of the service connection
        associated with the REST request.

        :rtype: String
        :return: The (TCP) port of the service connection.
        """

        return self.get_connection_address()[1]

    def field(
        self, name, default=None, cast=None, mandatory=False, split=False, token=","
    ):
        controller = self._get_controller()
        if not controller:
            return default
        return controller.get_field(
            self,
            name,
            default=default,
            cast_type=cast,
            mandatory=mandatory,
            split=split,
            token=token,
        )

    def field_s(self, name, value):
        controller = self._get_controller()
        if not controller:
            return
        return controller.set_field(self, name, value)

    def form(self, name, default=None, cast=None, required=False):
        controller = self._get_controller()
        if not controller:
            return default
        form_data = controller.process_form_data(self)
        if required and not name in form_data:
            raise ValueError("%s not found" % name)
        value = form_data.get(name, default)
        if cast and not value in (None, ""):
            value = cast(value)
        return value

    @property
    def scheme(self):
        return

    def _sslify(self):
        """
        Verifies if the current request is meant to be established
        under a secure connection and if that's the case enforces
        such connection by redirecting the request.
        """

        if not self.force_ssl:
            return

        is_secure = self.request.is_secure()
        host = self.request.get_header("Host")

        if not host:
            return
        if is_secure:
            return

        url = "https://" + host + self.request.original_path
        self.redirect(url, quote=False)

    def _update_session_cookie(self):
        """
        Updates the current session.
        This method retrieves information from the cookie to
        update the session based in the session id.
        """

        # in case there's already a loaded session for
        # the current REST request returns immediately
        if self._session:
            return

        # retrieves the cookie value from the request
        cookie_value = self.request.get_header("Cookie")

        # in case there is not valid cookie value,
        # must return immediately
        if not cookie_value:
            return

        # creates a new cookie, using the header value of
        # it and then parses it to populate the attributes
        cookie = Cookie(cookie_value)
        cookie.parse()

        # retrieves the session id from the multiple possible
        # values from the cookie
        session_id = cookie.get_attribute("sid")
        session_id = cookie.get_attribute("session_id", session_id)

        # in case there is no session id defined in the
        # current cookie, must return immediately
        if not session_id:
            return

        # tries to retrieve the session from the session id
        # this value may be invalid (not set) in case no
        # session could be retrieved from session id
        self._session = self.rest.get_session(session_id)

        # if no session is selected, raises an invalid session
        # exception to indicate the error
        if not self._session:
            raise exceptions.InvalidSession("no session started or session timed out")

    def _update_session_attribute(self):
        """
        Updates the current session.
        This method retrieves information from the attribute to
        update the session based in the session id.
        """

        # in case there's already a loaded session for
        # the current REST request returns immediately
        if self._session:
            return

        # retrieves the session id attribute value from the request
        # using the multiple possible attribute values
        session_id = self.request.get_attribute("sid")
        session_id = self.request.get_attribute("session_id", session_id)

        # in case there is no valid session id
        # returns immediately
        if not session_id:
            return

        # retrieves the session from the session id and if
        # no session is selected, raises an invalid session
        # exception to indicate the error
        self._session = self.rest.get_session(session_id)
        if not self._session:
            raise exceptions.InvalidSession("no session started or session timed out")

    def _get_controller(self):
        """
        Tries to retrieve an underlying controller object
        for the current request.

        The controller value may or may not be defined and
        so a calling to this method is required to avoid
        any exception raising.

        :rtype: Controller
        :return: The controller retrieved from the current
        request instance, or an invalid value in case it was
        not possible to find it.
        """

        if not hasattr(self, "controller"):
            return None
        return self.controller

    def _get_domain(self):
        """
        Retrieves the domain using the HTTP request header
        host value.

        :rtype: String
        :return: The currently used domain.
        """

        # retrieves the host value from the request headers
        host = self.request.get_header("Host")

        # in case the host is not defined, returns an invalid
        # value immediately, can't parse any value
        if not host:
            return None

        # retrieves the domain removing the port part
        # of the host value
        domain = host.rsplit(":", 1)[0]

        # returns the domain
        return domain


class RESTSession(object):
    """
    The REST session class, defining the abstract interfaces
    that should be used by any of the concrete session
    implementations that are going to be created at runtime.
    """

    STORAGE = None
    """ The global storage object that is going to be used for
    the storage of (in-memory) data representing the current
    session state, this should be used only for the trivial and
    simplified session implementations """

    GC_PENDING = True
    """ The global flag that indicates if a garbage collection
    (gc) operation is pending for the current session class, if
    this value is unset the next session access should trigger
    a garbage collection operation (may block some time) """

    session_id = None
    """ The session id used to securely identify each
    session, this value should be secure enough to avoid
    session tampering (could pose a security risk) """

    timeout = None
    """ The timeout value in seconds for the session, this
    value is going to be used as the basis for the calculus
    of the expire time """

    maximum_timeout = None
    """ The maximum timeout value consisting of an hard value
    on until when the session may be extended using the typical
    touch mechanism """

    expire_time = None
    """ The expire time as seconds since epoch from which the
    session is going to be considered expired and removed from
    the associated storage mechanism """

    creation_time = None
    """ The creation time as seconds since epoch of the session,
    the moment from which its complete lifetime is measured """

    cookie = None
    """ The cookie structure associated with the session this
    structure is going to be used in serialization """

    dirty = False
    """ Flag value that controls if the current session is considered
    dirty meaning that one of its value has changed during the
    current loading and that required an update on storage """

    attributes_map = {}
    """ The attributes map, that should be accessible much
    like a map using the set and get base interaction """

    _maximum_expire_time = None
    """ The maximum expire time, calculates using the provided
    maximum timeout value and should be an epoch based value """

    _access_lock = None
    """ The lock used to control the access to the session, this
    is required to avoid concurrent access the the session """

    def __init__(
        self,
        session_id=None,
        timeout=DEFAULT_TIMEOUT,
        maximum_timeout=DEFAULT_MAXIMUM_TIMEOUT,
    ):
        """
        Constructor of the class.

        :type session_id: String
        :param session_id: The session id.
        :type timeout: float
        :param timeout: The timeout.
        :type maxmimum_timeout: float
        :param maxmimum_timeout: The maximum timeout.
        """

        self.session_id = session_id
        self.timeout = timeout
        self.maximum_timeout = maximum_timeout
        self.creation_time = time.time()

        self.dirty = True
        self.attributes_map = {}

        self._access_lock = threading.RLock()

        # generates the expire time from the
        # current time and the given timeout
        # and maximum timeout
        self._generate_expire_time(timeout, maximum_timeout)

    def __getstate__(self):
        return dict(
            session_id=self.session_id,
            timeout=self.timeout,
            maximum_timeout=self.maximum_timeout,
            expire_time=self.expire_time,
            creation_time=self.creation_time,
            attributes_map=self.attributes_map,
            _maximum_expire_time=self._maximum_expire_time,
        )

    def __setstate__(self, state):
        self.session_id = state["session_id"]
        self.timeout = state["timeout"]
        self.maximum_timeout = state["maximum_timeout"]
        self.expire_time = state["expire_time"]
        self.attributes_map = state["attributes_map"]
        self._maximum_expire_time = state["_maximum_expire_time"]
        self._access_lock = threading.RLock()

        # restores the creation time in a safe fashion, as the sessions
        # stored before it started to be kept have no creation time
        self.creation_time = state.get("creation_time", None)

    @classmethod
    def load(cls):
        cls.STORAGE = cls.STORAGE or dict()
        cls.GC_PENDING = True

    @classmethod
    def unload(cls):
        cls.STORAGE = None
        cls.GC_PENDING = False

    @classmethod
    def clear(cls):
        cls.STORAGE.clear()

    @classmethod
    def count(cls):
        return len(cls.STORAGE)

    @classmethod
    def keys(cls):
        if not cls.STORAGE:
            cls.load()
        for key in cls.STORAGE:
            yield key

    @classmethod
    def new(cls, *args, **kwargs):
        if not cls.STORAGE:
            cls.load()
        session = cls(*args, **kwargs)
        cls.STORAGE[session.session_id] = session
        return session

    @classmethod
    def get_s(cls, sid):
        if not cls.STORAGE:
            cls.load()
        if cls.GC_PENDING:
            cls.gc()
        session = cls.STORAGE.get(sid, None)
        if not session:
            return session
        is_expired = session.is_expired()
        if is_expired:
            cls.expire(sid)
        session = None if is_expired else session
        return session

    @classmethod
    def expire(cls, sid):
        del cls.STORAGE[sid]

    @classmethod
    def gc(cls):
        cls.GC_PENDING = False
        expired_sids = []
        for sid in cls.STORAGE:
            session = cls.STORAGE.get(sid, None)
            if not session:
                continue
            is_expired = session.is_expired()
            if is_expired:
                expired_sids.append(sid)
        for sid in expired_sids:
            cls.expire(sid)

    def update(self, domain=None, include_sub_domain=False, secure=False):
        self.start(domain=domain, include_sub_domain=include_sub_domain, secure=secure)

    def start(self, domain=None, include_sub_domain=False, secure=False):
        """
        Starts the current session.

        :type domain: String
        :param domain: The domain to be used by the cookie.
        :type include_sub_domain: bool
        :param include_sub_domain: Controls if the sub domain should be included.
        :type secure: bool
        :param secure: Controls if the cookie should be considered secure,
        and only available through secure connections.
        """

        current_timestamp = time.time()
        expires_timestamp = current_timestamp + DEFAULT_EXPIRATION_DELTA_TIMESTAMP
        expires_date_time = datetime.datetime.utcfromtimestamp(expires_timestamp)
        expires_date_time_formatted = expires_date_time.strftime(DATE_FORMAT)

        self.cookie = Cookie()
        self.cookie.set_main_attribute_name("session_id")
        self.cookie.set_attribute("session_id", self.session_id)
        self.cookie.set_attribute("lang", DEFAULT_LANG_VALUE)
        self.cookie.set_attribute("expires", expires_date_time_formatted)

        self._set_domain(domain, include_sub_domain)
        self._set_secure(secure)

    def stop(self, domain=None, include_sub_domain=False, secure=False):
        """
        Stops the current session.

        :type domain: String
        :param domain: The domain used by the cookie.
        :type include_sub_domain: bool
        :param include_sub_domain: Controls if the sub domain should be included.
        :type secure: bool
        :param secure: Controls if the cookie should be considered secure,
        and only available through secure connections.
        """

        self.session_id = None

        self.cookie = Cookie()
        self.cookie.set_main_attribute_name("session_id")
        self.cookie.set_attribute("session_id", "")
        self.cookie.set_attribute("lang", DEFAULT_LANG_VALUE)
        self.cookie.set_attribute("expires", DEFAULT_EXPIRATION_DATE)

        self._set_domain(domain, include_sub_domain)
        self._set_secure(secure)

    def update_expire_time(self, dirty_interval=DEFAULT_DIRTY_INTERVAL):
        """
        Updates the expire time value according to the currently
        defined timeout and maximum timeout values.

        This update will mark the current session as dirty only
        in case the expire time delta exceeds the provided interval.

        :type dirty_interval: float
        :param dirty_interval: The minimum amount of seconds (delta) that
        must be defined between the original and the new expire time, so
        that the current session will be marked as dirty (and flushed).
        This value helps maintaining performance in session management.
        """

        original = self.expire_time
        self._generate_expire_time(self.timeout, self.maximum_timeout)
        should_mark = self.expire_time - original >= dirty_interval
        if should_mark:
            self.mark()

    def lock(self):
        """
        Locks the session so that any subsequent access to
        the underlying logic will block the call.
        """

        self._access_lock.acquire()

    def release(self):
        """
        Releases the lock for the access to the session, any
        subsequent access to the session will be "allowed".
        """

        self._access_lock.release()

    def flush(self):
        self.mark(dirty=False)

    def mark(self, dirty=True):
        self.dirty = dirty

    def is_expired(self):
        return time.time() > self.expire_time

    def is_dirty(self):
        return self.dirty

    def get_session_id(self):
        return self.session_id

    def set_session_id(self, session_id):
        self.session_id = session_id

    def get_timeout(self):
        return self.timeout

    def set_timeout(self, timeout):
        self.timeout = timeout

    def get_maximum_timeout(self):
        return self.maximum_timeout

    def set_maximum_timeout(self, maximum_timeout):
        self.maximum_timeout = maximum_timeout

    def get_expire_time(self):
        return self.expire_time

    def set_expire_time(self, expire_time):
        self.expire_time = expire_time

    def get_creation_time(self):
        return self.creation_time

    def get_cookie(self):
        return self.cookie

    def set_cookie(self, cookie):
        self.cookie = cookie

    def get_remaining(self):
        remaining = self.expire_time - time.time()
        return 0 if remaining < 0 else remaining

    def get_name(self):
        cls = self.__class__
        return cls.__name__

    def get_attribute(self, attribute_name, default=None):
        """
        Retrieves the attribute value for the given
        attribute name. Note that it's possible to provide
        a default value so that such value is returned when
        no value is found in the current session.

        :type attribute_name: String
        :param attribute_name: The name of the attribute to retrieve.
        :type default: Object
        :param default: The fallback value to be returned when no
        value is found for the provided name.
        :rtype: Object
        :return: The retrieved attribute value according to the
        provided name (as defined in specification).
        """

        return self.attributes_map.get(attribute_name, default)

    def set_attribute(self, attribute_name, attribute_value):
        """
        Sets the attribute with the given name with the
        provided value.

        :type attribute_name: String
        :param attribute_name: The name of the attribute to set.
        :type attribute_value: String
        :param attribute_value: The attribute value to set.
        """

        self.attributes_map[attribute_name] = attribute_value
        self.mark()

    def unset_attribute(self, attribute_name):
        """
        Unsets the attribute with the given name.

        :type attribute_name: String
        :param attribute_name: The name of the attribute to unset.
        """

        if not attribute_name in self.attributes_map:
            return
        del self.attributes_map[attribute_name]
        self.mark()

    def get_attributes_map(self):
        """
        Retrieves the attributes map.

        :rtype: Dictionary
        :return: The attributes map.
        """

        return self.attributes_map

    def set_attributes_map(self, attributes_map):
        """
        Sets the attributes map.

        :type attributes_map: Dictionary
        :param attributes_map: The attributes map.
        """

        self.attributes_map = attributes_map
        self.mark()

    def _set_domain(self, domain, include_sub_domain=False):
        """
        Sets the domain "attributes" in the session cookie.

        An optional include sub domains attribute may be used
        to allow the cookie to be propagated to sub domains
        (by default it's disabled).

        :type domain: String
        :param domain: The domain used by the cookie.
        :type include_sub_domain: bool
        :param include_sub_domain: Controls if the sub domain should be included.
        """

        # in case the domain is not defined defined
        # should return immediately
        if not domain:
            return

        # sets the domain in the cookie
        self.cookie.set_attribute("path", "/")

        # in case the domain is local, returns immediately
        # to avoid problems in the browser
        if domain in LOCALHOST_VALUES:
            return

        # in case the domain is "valid" and sub domains
        # flag is active, sets the domain in the cookie
        # (including sub domains) otherwise sets only the
        # current domain in the cookie
        if include_sub_domain:
            self.cookie.set_attribute("domain", "." + domain)
        else:
            self.cookie.set_attribute("domain", domain)

    def _set_secure(self, secure=False):
        """
        Sets the secure "attributes" in the session cookie.

        An optional include sub domains may be used to allow
        the cookie to be propagated to sub domains (by default
        it's disabled).

        :type secure: bool
        :param secure: Flag that controls if the cookie should
        be considered secure.
        """

        # in case the secure flag is set adds the simple secure
        # attribute to the cookie
        if secure:
            self.cookie.set_attribute("secure")

    def _generate_expire_time(self, timeout, maximum_timeout):
        """
        Generates the expire time value from the
        given timeout value using the current time.
        The maximum timeout is used to control the generated
        expire time, and for calculation of the maximum expire time.

        :type timeout: float
        :param timeout: The timeout value to be
        used for expire time generation.
        :type maximum_timeout: float
        :param maximum_timeout: The maximum timeout value to be
        used to control the new expire time.
        """

        # retrieves the current time for
        # expire time calculation
        current_time = time.time()

        # calculates the maximum expire time in case it's not defined
        # as the sum of the current time and the maximum timeout
        if not self._maximum_expire_time:
            self._maximum_expire_time = current_time + maximum_timeout

        # calculates the (new) expire time by incrementing the timeout
        # to the currently defined time (extending session lifetime)
        expire_time = current_time + timeout

        # sets the expire time as the calculated expire time
        # or as the maximum expire time in case it's smaller
        self.expire_time = (
            expire_time
            if self._maximum_expire_time > expire_time
            else self._maximum_expire_time
        )


class ShelveSession(RESTSession):
    """
    Shelve based implementation of the REST session, meant
    to provide a minimal and simple persistence layer for
    the sessions to be created.

    The usage of this shelve based session is restricted
    to the fact that it's not thread safe and so it should
    never be used under at concurrent based environment.
    """

    SHELVE = None
    """ The global reference to the shelve file that is
    going to be used in the session storage process, this
    variable starts with the unset value (not loaded) """

    @classmethod
    def load(cls, file_path="session.shelve"):
        super(ShelveSession, cls).load()
        base_path = colony.conf("SESSION_PATH", "")
        base_path = os.path.abspath(base_path)
        exists_path = os.path.exists(base_path)
        if not exists_path:
            os.makedirs(base_path)
        file_path = os.path.join(base_path, file_path)
        cls.SHELVE = cls.SHELVE or shelve.open(file_path, protocol=2, writeback=True)

    @classmethod
    def unload(cls):
        super(ShelveSession, cls).unload()
        if cls.SHELVE:
            cls.SHELVE.close()
        cls.SHELVE = None

    @classmethod
    def clear(cls):
        cls.SHELVE.clear()

    @classmethod
    def count(cls):
        return len(cls.SHELVE)

    @classmethod
    def keys(cls):
        if cls.SHELVE == None:
            cls.load()
        for key in cls.SHELVE:
            yield key

    @classmethod
    def new(cls, *args, **kwargs):
        if cls.SHELVE == None:
            cls.load()
        session = cls(*args, **kwargs)
        cls.SHELVE[session.session_id] = session
        return session

    @classmethod
    def get_s(cls, sid):
        if cls.SHELVE == None:
            cls.load()
        if cls.GC_PENDING:
            cls.gc()
        session = cls.SHELVE.get(sid, None)
        if not session:
            return session
        is_expired = session.is_expired()
        if is_expired:
            cls.expire(sid)
        session = None if is_expired else session
        return session

    @classmethod
    def expire(cls, sid):
        del cls.SHELVE[sid]

    @classmethod
    def gc(cls):
        cls.GC_PENDING = False
        expired_sids = []
        for sid in cls.SHELVE:
            session = cls.SHELVE.get(sid, None)
            if not session:
                continue
            is_expired = session.is_expired()
            if is_expired:
                expired_sids.append(sid)
        for sid in expired_sids:
            cls.expire(sid)

    def flush(self):
        if not self.is_dirty():
            return
        cls = self.__class__
        self.mark(dirty=False)
        cls.SHELVE.sync()


class RedisSession(RESTSession):
    """
    Redis based session that uses a Redis server to store a
    serialized version of the session associated with string
    based session identifier values.

    This is a thread/concurrent safe session implementation that
    may be used for highly parallel scenarios where scaling is
    a priority (and a requirement).

    To be able to use this session the proper configuration
    variables must be set to define the connection with Redis.
    """

    REDIS = None
    """ The underlying Redis connection object that will be
    used for the storage and loading of sessions, this connection
    is supposed to be permanent and auto-reconnection possible """

    BGSAVE = False
    """ The global configuration variable that controls if the
    current Redis infra-structure should trigger a background
    save (bgsave) operation on each flush, disabled by default
    as each save rewrites the complete dataset to the disk of
    the Redis server (may be enabled with `SESSION_BGSAVE`) """

    @classmethod
    def load(cls, bgsave=None):
        super(RedisSession, cls).load()
        import redis

        url = colony.conf("REDISTOGO_URL", None)
        if not url:
            raise RuntimeError("invalid Redis URL")
        if bgsave == None:
            bgsave = colony.conf("SESSION_BGSAVE", False, cast=bool)
        cls.BGSAVE = bgsave
        cls.REDIS = cls.REDIS or redis.from_url(url)
        cls.REDIS.ping()

    @classmethod
    def unload(cls):
        super(RedisSession, cls).unload()
        cls.REDIS = None

    @classmethod
    def clear(cls):
        cls.REDIS.flushdb()

    @classmethod
    def count(cls):
        if not cls.REDIS:
            cls.load()
        return cls.REDIS.dbsize()

    @classmethod
    def keys(cls):
        if not cls.REDIS:
            cls.load()
        cursor = 0
        while True:
            cursor, partial = cls.REDIS.scan(cursor=cursor)
            for key in partial:
                if isinstance(key, bytes):
                    key = key.decode("utf-8")
                yield key
            if cursor == 0:
                break

    @classmethod
    def new(cls, *args, **kwargs):
        if not cls.REDIS:
            cls.load()
        session = cls(*args, **kwargs)
        remaining = session.get_remaining()
        session_s = colony.legacy.cPickle.dumps(session, protocol=2)
        cls.REDIS.setex(session.session_id, value=session_s, time=int(remaining))
        return session

    @classmethod
    def get_s(cls, sid):
        if not cls.REDIS:
            cls.load()
        session_s = cls.REDIS.get(sid)
        if not session_s:
            return session_s
        session = colony.legacy.cPickle.loads(session_s)
        if not isinstance(session, RESTSession):
            cls.expire(sid)
            return None
        is_expired = session.is_expired()
        if is_expired:
            cls.expire(sid)
        session = None if is_expired else session
        return session

    @classmethod
    def expire(cls, sid):
        cls.REDIS.delete(sid)

    def flush(self):
        if not self.is_dirty():
            return
        cls = self.__class__
        self.mark(dirty=False)
        remaining = self.get_remaining()
        session_s = colony.legacy.cPickle.dumps(self, protocol=2)
        cls.REDIS.setex(self.session_id, value=session_s, time=int(remaining))
        if not cls.BGSAVE:
            return
        try:
            cls.REDIS.bgsave()
        except Exception:
            pass


class Cookie(object):
    """
    The cookie class representing an HTTP cookie.
    This class may be used for both parsing and
    serialization of a cookie structure.
    """

    string_value = None
    """ The string value with the serialized content
    of the cookie, this value is going to be used in
    the parsing operation as the basis for parsing """

    main_attribute_name = None
    """ The main attribute name, that consists of the
    main value from which the cookie will be created
    (eg: the session identifier) """

    attributes_map = {}
    """ The attributes map associating each of the
    attribute names with the corresponding value """

    def __init__(self, string_value=None):
        """
        Constructor of the class.

        :type string_value: String
        :param string_value: The cookie string value.
        """

        self.string_value = string_value

        self.attributes_map = {}

    def parse(self):
        """
        Parses the string value creating the attributes
        map, with all the name and values association.
        """

        # in case the string value is invalid, raises an invalid
        # cookie exception to indicate the parsing problem
        if self.string_value == None:
            raise exceptions.InvalidCookie("invalid cookie string value")

        # retrieves the value pairs by splitting the
        # string value, this is the default way of
        # separating the various parts of a cookie
        value_pairs = self.string_value.split(";")

        # iterates over all the value pairs to
        # retrieve the name and value pairs
        for value_pair in value_pairs:
            # strips the value pair to remove
            # extra white spaces and then splits
            # the value pair (into name and value)
            value_pair_stripped = value_pair.strip()
            value_splitted = value_pair_stripped.split("=")

            # verifies if the length of the value splitted is
            # the expected one (conformant with key value) and
            # for such situations unpacks the value normally
            # otherwise sets the first value as the name and
            # the value as an invalid/unset value
            if len(value_splitted) == 2:
                name, value = value_splitted
            else:
                name = value_splitted[0]
                value = None

            # sets the value in the attributes map
            self.attributes_map[name] = value

    def serialize(self):
        """
        Serializes the cookie into a string value, using
        the current attributes map.

        :rtype: String
        :return: The linear version of the cookie as default
        serialized value according to HTTP specification.
        """

        # starts the string value
        string_value = str()

        # in case the main attribute name exists and exists in the
        # attributes map
        if self.main_attribute_name and self.main_attribute_name in self.attributes_map:
            # retrieves the main attribute value
            main_attribute_value = self.attributes_map[self.main_attribute_name]

            # serializes the main attribute
            serialized_attribute = self._serialize_attribute(
                self.main_attribute_name, main_attribute_value
            )

            # appends the serialized attribute to the string value
            string_value += serialized_attribute

        # iterates over all the attribute name and value in
        # the attributes map
        for attribute_name, attribute_value in colony.legacy.items(self.attributes_map):
            # in case the attribute is not the main one
            if not attribute_name == self.main_attribute_name:
                # serializes the attribute and appends the serialized
                # attribute to the string value
                serialized_attribute = self._serialize_attribute(
                    attribute_name, attribute_value
                )
                string_value += serialized_attribute

        # returns the string value, representing the serialized version
        # of the cookie as per HTTP specification
        return string_value

    def get_attribute(self, attribute_name, default=None):
        """
        Retrieves an attribute using the attribute name.

        :type attribute_name: String
        :param attribute_name: The name of the attribute to retrieve.
        :type default: Object
        :param default: The default value to be returned in
        case no attribute with the given name is found.
        :rtype: Object
        :return: The attribute value for the provided name.
        """

        return self.attributes_map.get(attribute_name, default)

    def set_attribute(self, attribute_name, attribute_value=None):
        """
        Retrieves an attribute using the attribute name.

        :type attribute_name: String
        :param attribute_name: The name of the attribute to set.
        :type attribute_value: Object
        :param attribute_value: The value of the attribute to set.
        """

        self.attributes_map[attribute_name] = attribute_value

    def set_main_attribute_name(self, main_attribute_name):
        """
        Sets the main attribute name.

        :type main_attribute_name: String
        :param main_attribute_name: The main attribute name.
        """

        self.main_attribute_name = main_attribute_name

    def _serialize_attribute(self, attribute_name, attribute_value=None):
        """
        Serializes the given attribute (name and value) into
        a valid cookie string.

        In case no attribute value is provided the attribute
        is considered to be singleton no equal sign.

        :type attribute_name: String
        :param attribute_name: The name of the attribute to be serialized.
        :type attribute_value: Object
        :param attribute_value: The of the attribute to be serialized.
        :rtype: String
        :return: The serialized for of the name and attribute pair.
        """

        # converts the attribute into the correct key value
        # pair defaulting to a single name attribute in case
        # no value is defined (default fallback strategy)
        if attribute_value == None:
            return attribute_name + ";"
        else:
            return attribute_name + "=" + str(attribute_value) + ";"
