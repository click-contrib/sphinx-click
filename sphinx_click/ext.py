import asyncio
import functools
import importlib.metadata
import inspect
import re
import sys
import traceback
import warnings
from collections.abc import Callable, Generator, Iterable, Sequence
from enum import Enum
from types import ModuleType
from typing import Any, ClassVar, Literal, cast

import click

try:
    import asyncclick as _asyncclick
except ImportError:
    asyncclick: ModuleType | None = None
else:
    asyncclick = _asyncclick
from docutils import nodes, statemachine
from docutils.parsers import rst
from docutils.parsers.rst import directives
from sphinx import application
from sphinx.ext.autodoc.mock import mock
from sphinx.util import logging
from sphinx.util import nodes as sphinx_nodes

LOG = logging.getLogger(__name__)

NESTED_COMPLETE = 'complete'
NESTED_FULL = 'full'
NESTED_SHORT = 'short'
NESTED_NONE = 'none'
NestedT = Literal['complete', 'full', 'short', 'none'] | None

ANSI_ESC_SEQ_RE = re.compile(r'\x1B\[\d+(;\d+){0,2}m', flags=re.MULTILINE)

CLICK_VERSION = tuple(
    int(x) for x in importlib.metadata.version('click').split('.')[0:2]
)


def _get_click_module(obj: object) -> ModuleType:
    """Select the backend without making installed AsyncClick affect Click CLIs."""
    if asyncclick is not None and isinstance(
        obj, (asyncclick.Command, asyncclick.Parameter)
    ):
        return asyncclick
    return click


_T_Formatter = Callable[[click.Context], Generator[str, None, None]]


def _process_lines(event_name: str) -> Callable[[_T_Formatter], _T_Formatter]:
    def decorator(func: _T_Formatter) -> _T_Formatter:
        @functools.wraps(func)
        def process_lines(ctx: click.Context) -> Generator[str, None, None]:
            lines = list(func(ctx))
            if "sphinx-click-env" in ctx.meta:
                ctx.meta["sphinx-click-env"].events.emit(event_name, ctx, lines)
            yield from lines

        return process_lines

    return decorator


def _indent(text: str, level: int = 1) -> str:
    prefix = ' ' * (4 * level)

    def prefixed_lines() -> Generator[str, None, None]:
        for line in text.splitlines(True):
            yield (prefix + line if line.strip() else line)

    return ''.join(prefixed_lines())


def _get_usage(ctx: click.Context) -> str:
    """Alternative, non-prefixed version of 'get_usage'."""
    formatter = ctx.make_formatter()
    pieces = ctx.command.collect_usage_pieces(ctx)
    formatter.write_usage(ctx.command_path, ' '.join(pieces), prefix='')
    return formatter.getvalue().rstrip('\n')


def _get_help_record(ctx: click.Context, opt: click.core.Option) -> tuple[str, str]:
    """Re-implementation of click.Opt.get_help_record.

    The variant of 'get_help_record' found in Click makes uses of slashes to
    separate multiple opts, and formats option arguments using upper case. This
    is not compatible with Sphinx's 'option' directive, which expects
    comma-separated opts and option arguments surrounded by angle brackets [1].

    [1] http://www.sphinx-doc.org/en/stable/domains.html#directive-option
    """

    click = _get_click_module(ctx.command)

    def _write_opts(opts: list[str]) -> str:
        rv, _ = click.formatting.join_options(opts)
        if not opt.is_flag and not opt.count:
            name = opt.name
            if opt.metavar:
                name = opt.metavar.lstrip('<[{($').rstrip('>]})$')
            rv += f' <{name}>'
        return rv  # type: ignore

    rv = [_write_opts(opt.opts)]
    if opt.secondary_opts:
        rv.append(_write_opts(opt.secondary_opts))

    out = []
    if opt.help:
        if opt.required:
            out.append(f'**Required** {opt.help}')
        else:
            out.append(opt.help)
    else:
        if opt.required:
            out.append('**Required**')

    extras = []

    show_default: bool | str | None
    if opt.show_default is not None:
        show_default = opt.show_default
    else:
        show_default = ctx.show_default

    if isinstance(show_default, str):
        # Starting from Click 7.0 show_default can be a string. This is
        # mostly useful when the default is not a constant and
        # documentation thus needs a manually written string.
        extras.append(
            ':default: ``{!r}``'.format(ANSI_ESC_SEQ_RE.sub('', show_default))
        )
    elif show_default and callable(opt.default):
        extras.append(':default: ``(dynamic)``')
    elif show_default and opt.default is not None:
        default = (
            ', '.join(repr(d) for d in opt.default)
            if isinstance(opt.default, (list, tuple))
            else repr(opt.default)
        )
        # Like Click, show nothing for an empty sequence. Empty inline literals
        # are not valid reStructuredText and would be parsed as a section title.
        if default:
            extras.append(f':default: ``{default}``')

    if isinstance(opt.type, click.Choice):
        choices = (x.name if isinstance(x, Enum) else str(x) for x in opt.type.choices)
        extras.append(':options: {}'.format(' | '.join(choices)))

    if isinstance(opt.type, (click.IntRange, click.FloatRange)):
        minimum = opt.type.min
        maximum = opt.type.max
        lower_op = '<' if opt.type.min_open else '<='
        upper_op = '<' if opt.type.max_open else '<='
        range_description = ''
        if minimum is not None and maximum is not None:
            range_description = f'{minimum}{lower_op}x{upper_op}{maximum}'
        elif minimum is not None and not (opt.count and minimum == 0):
            # Click omits the implicit, unbounded range of a count option.
            op = '>' if opt.type.min_open else '>='
            range_description = f'x{op}{minimum}'
        elif maximum is not None:
            range_description = f'x{upper_op}{maximum}'
        if range_description:
            extras.append(f':range: ``{range_description}``')

    if extras:
        if out:
            out.append('')

        out.extend(extras)

    return ', '.join(rv), '\n'.join(out)


def _format_help(help_string: str) -> Generator[str, None, None]:
    help_string = inspect.cleandoc(ANSI_ESC_SEQ_RE.sub('', help_string))

    bar_enabled = False
    for line in statemachine.string2lines(
        help_string, tab_width=4, convert_whitespace=True
    ):
        if line == '\b':
            bar_enabled = True
            continue
        if line == '':
            bar_enabled = False
        line = '| ' + line if bar_enabled else line
        yield line
    yield ''


@_process_lines("sphinx-click-process-description")
def _format_description(ctx: click.Context) -> Generator[str, None, None]:
    """Format the description for a given `click.Command`.

    We parse this as reStructuredText, allowing users to embed rich
    information in their help messages if they so choose.
    """
    help_string = ctx.command.help or ctx.command.short_help
    if help_string:
        yield from _format_help(help_string)


@_process_lines("sphinx-click-process-usage")
def _format_usage(ctx: click.Context) -> Generator[str, None, None]:
    """Format the usage for a `click.Command`."""
    yield '.. code-block:: shell'
    yield ''
    for line in _get_usage(ctx).splitlines():
        yield _indent(line)
    yield ''


def _format_option(
    ctx: click.Context, opt: click.core.Option
) -> Generator[str, None, None]:
    """Format the output for a `click.core.Option`."""
    opt_help = _get_help_record(ctx, opt)

    yield f'.. option:: {opt_help[0]}'
    if opt_help[1]:
        yield ''
        bar_enabled = False
        for line in statemachine.string2lines(
            ANSI_ESC_SEQ_RE.sub('', opt_help[1]), tab_width=4, convert_whitespace=True
        ):
            if line == '\b':
                bar_enabled = True
                continue
            if line == '':
                bar_enabled = False
            line = '| ' + line if bar_enabled else line
            yield _indent(line)


@_process_lines("sphinx-click-process-options")
def _format_options(ctx: click.Context) -> Generator[str, None, None]:
    """Format all `click.Option` for a `click.Command`."""
    click = _get_click_module(ctx.command)
    # the hidden attribute is part of click 7.x only hence use of getattr
    params = [
        param
        for param in ctx.command.params
        if isinstance(param, click.core.Option) and not getattr(param, 'hidden', False)
    ]

    for param in params:
        yield from _format_option(ctx, param)
        yield ''


def _format_argument(
    arg: click.Argument, show_label: bool = True
) -> Generator[str, None, None]:
    """Format the output of a `click.Argument`."""
    yield f'.. option:: {arg.human_readable_name}'
    if show_label:
        yield ''
        yield _indent(
            '{} argument{}'.format(
                'Required' if arg.required else 'Optional',
                '(s)' if arg.nargs != 1 else '',
            )
        )
    # Subclasses of click.Argument may add a `help` attribute (like typer.main.TyperArgument)
    help = getattr(arg, 'help', None)
    if help:
        yield ''
        help_string = ANSI_ESC_SEQ_RE.sub('', help)
        for line in _format_help(help_string):
            yield _indent(line)


@_process_lines("sphinx-click-process-arguments")
def _format_arguments(ctx: click.Context) -> Generator[str, None, None]:
    """Format all `click.Argument` for a `click.Command`."""
    click = _get_click_module(ctx.command)
    params = [x for x in ctx.command.params if isinstance(x, click.Argument)]
    env = ctx.meta.get('sphinx-click-env')
    show_label = env is None or env.config.sphinx_click_show_argument_labels

    for param in params:
        yield from _format_argument(param, show_label)
        yield ''


def _format_envvar(
    param: click.Parameter,
    *,
    hide_arguments: bool = False,
) -> Generator[str, None, None]:
    """Format the envvars of a `click.Option` or `click.Argument`."""
    yield f'.. envvar:: {param.envvar}'
    yield '   :noindex:'
    yield ''
    click = _get_click_module(param)
    if isinstance(param, click.Argument):
        param_ref = param.human_readable_name
        if hide_arguments:
            yield _indent(f'Provide a default for ``{param_ref}``')
            return
    else:
        # if a user has defined an opt with multiple "aliases", always use the
        # first. For example, if '--foo' or '-f' are possible, use '--foo'.
        param_ref = param.opts[0]

    yield _indent(f'Provide a default for :option:`{param_ref}`')


@_process_lines("sphinx-click-process-envvars")
def _format_envvars(ctx: click.Context) -> Generator[str, None, None]:
    """Format all envvars for a `click.Command`."""

    hide_arguments = ctx.meta.get('sphinx-click-hide-arguments', False)
    auto_envvar_prefix = ctx.auto_envvar_prefix
    if auto_envvar_prefix is not None:
        params = []
        for param in ctx.command.params:
            if not param.envvar:
                param.envvar = f"{auto_envvar_prefix}_{param.name.upper()}"
            params.append(param)
    else:
        params = [x for x in ctx.command.params if x.envvar]

    for param in params:
        yield '.. _{command_name}-{param_name}-{envvar}:'.format(
            command_name=ctx.command_path.replace(' ', '-'),
            param_name=param.name,
            envvar=param.envvar,
        )
        yield ''
        yield from _format_envvar(param, hide_arguments=hide_arguments)
        yield ''


def _format_subcommand(name: str, command: click.Command) -> Generator[str, None, None]:
    """Format a sub-command of a `click.Command` or `click.Group`."""
    yield f'.. object:: {name}'

    short_help = command.get_short_help_str(limit=sys.maxsize)

    if short_help:
        yield ''
        for line in statemachine.string2lines(
            short_help, tab_width=4, convert_whitespace=True
        ):
            yield _indent(line)


@_process_lines("sphinx-click-process-epilog")
def _format_epilog(ctx: click.Context) -> Generator[str, None, None]:
    """Format the epilog for a given `click.Command`.

    We parse this as reStructuredText, allowing users to embed rich
    information in their help messages if they so choose.
    """
    if ctx.command.epilog:
        yield from _format_help(ctx.command.epilog)


def _get_lazyload_commands(ctx: click.Context) -> dict[str, click.Command]:
    group = cast(click.Group, ctx.command)

    def discover() -> dict[str, click.Command]:
        commands = {}
        for command in group.list_commands(ctx):
            commands[command] = cast(click.Command, group.get_command(ctx, command))
        return commands

    if _get_click_module(group) is click:
        with ctx.scope():
            return discover()

    # AsyncClick has an asynchronous context manager, even though its command
    # discovery methods are synchronous. Sphinx's directive runs synchronously.
    async def discover_async() -> dict[str, click.Command]:
        async with cast(Any, ctx).scope():
            return discover()

    return asyncio.run(discover_async())


def _filter_commands(
    ctx: click.Context,
    commands: list[str] | None = None,
) -> list[tuple[str, click.Command]]:
    """Return selected commands with their registered names."""
    click = _get_click_module(ctx.command)
    version = tuple(
        int(x) for x in importlib.metadata.version(click.__name__).split('.')[:2]
    )
    # click 8.2.0 deprecated MultiCommand and made it a subclass of Group
    if version >= (8, 2):
        group_cls = click.Group
    else:
        group_cls = click.MultiCommand

    lookup = getattr(ctx.command, 'commands', {})
    if not lookup and isinstance(ctx.command, group_cls):
        lookup = _get_lazyload_commands(ctx)

    if commands is None:
        return sorted(lookup.items())

    return [(name, lookup[name]) for name in commands if name in lookup]


def _format_command(
    ctx: click.Context,
    nested: NestedT,
    commands: list[str] | None = None,
) -> Generator[str, None, None]:
    """Format the output of `click.Command`."""
    if ctx.command.hidden:
        return None

    # description

    yield from _format_description(ctx)
    yield f'.. program:: {ctx.command_path}'

    # usage

    lines = list(_format_usage(ctx))
    if lines:
        # we use rubric to provide some separation without exploding the table
        # of contents
        yield '.. rubric:: Usage'
        yield ''

    for line in lines:
        yield line

    # options

    lines = list(_format_options(ctx))
    if lines:
        yield '.. rubric:: Options'
        yield ''

    for line in lines:
        yield line

    # arguments

    if not ctx.meta.get('sphinx-click-hide-arguments', False):
        lines = list(_format_arguments(ctx))
        if lines:
            yield '.. rubric:: Arguments'
            yield ''

        yield from lines

    # environment variables

    lines = list(_format_envvars(ctx))
    if lines:
        yield '.. rubric:: Environment variables'
        yield ''

    for line in lines:
        yield line

    # description

    for line in _format_epilog(ctx):
        yield line

    # if we're nesting commands, we need to do this slightly differently
    if nested in (NESTED_FULL, NESTED_NONE):
        return

    yield from _format_subcommand_summary(ctx, commands)


def _format_subcommand_summary(
    ctx: click.Context, commands: list[str] | None = None
) -> Generator[str, None, None]:
    subcommands = [
        (name, command)
        for name, command in _filter_commands(ctx, commands)
        if not command.hidden
    ]

    if subcommands:
        yield '.. rubric:: Commands'
        yield ''

    for name, command in subcommands:
        yield from _format_subcommand(name, command)
        yield ''


def nested(argument: str | None) -> NestedT:
    values = (NESTED_COMPLETE, NESTED_FULL, NESTED_SHORT, NESTED_NONE, None)

    if argument not in values:
        raise ValueError(
            "{} is not a valid value for ':nested:'; allowed values: {}".format(
                *directives.format_values(values)
            )
        )

    return cast(NestedT, argument)


class ClickDirective(rst.Directive):
    has_content = False
    required_arguments = 1
    option_spec: ClassVar[dict[str, Callable[[str], Any]] | None] = {
        'prog': directives.unchanged_required,
        'nested': nested,
        'maxdepth': directives.nonnegative_int,
        'commands': directives.unchanged,
        'show-nested': directives.flag,
        'hide-header': directives.flag,
        'hide-arguments': directives.flag,
    }

    def _load_module(self, module_path: str) -> click.Command | click.Group:
        """Load the module."""

        try:
            module_name, attr_name = module_path.split(':', 1)
        except ValueError:
            raise self.error(f'"{module_path}" is not of format "module:parser"')

        try:
            with mock(self.env.config.sphinx_click_mock_imports):
                mod = __import__(module_name, globals(), locals(), [attr_name])
        except (Exception, SystemExit) as exc:  # noqa
            err_msg = f'Failed to import "{attr_name}" from "{module_name}". '
            if isinstance(exc, SystemExit):
                err_msg += 'The module appeared to call sys.exit()'
            else:
                err_msg += (
                    f'The following exception was raised:\n{traceback.format_exc()}'
                )

            raise self.error(err_msg)

        if not hasattr(mod, attr_name):
            raise self.error(f'Module "{module_name}" has no attribute "{attr_name}"')

        parser = getattr(mod, attr_name)

        backend = _get_click_module(parser)
        if not isinstance(parser, (backend.Command, backend.Group)):
            raise self.error(
                f'"{type(parser)}" of type "{module_path}" is not click.Command or click.Group.'
                '"click.BaseCommand"'
            )
        return cast(click.Command, parser)

    def _generate_nodes(
        self,
        name: str,
        command: click.Command,
        parent: click.Context | None,
        nested: NestedT,
        commands: list[str] | None = None,
        semantic_group: bool = False,
        *,
        maxdepth: int = 0,
        current_depth: int = 0,
        hide_header: bool = False,
    ) -> list[nodes.Element]:
        """Generate the relevant Sphinx nodes.

        Format a `click.Group` or `click.Command`.

        :param name: Name of command, as used on the command line
        :param command: Instance of `click.Group` or `click.Command`
        :param parent: Instance of `click.Context`, or None
        :param nested: The granularity of subcommand details.
        :param commands: Display only listed commands or skip the section if
            empty
        :param semantic_group: Display command as title and description for
            `click.CommandCollection`.
        :param hide_header: Hide the root title and summary.
        :param maxdepth: Maximum subcommand depth, or zero for unlimited.
        :param current_depth: Command depth relative to the directive's root.
            Presentation-only command collection sources do not increase it.
        :returns: A list of nested docutil nodes
        """
        click = _get_click_module(command)
        ctx = click.Context(command, info_name=name, parent=parent)

        if command.hidden:
            return []

        # Title

        section: nodes.Element
        if hide_header:
            section = nodes.container()
        else:
            section = nodes.section(
                '',
                nodes.title(text=name),
                ids=[nodes.make_id(ctx.command_path)],
                names=[nodes.fully_normalize_name(ctx.command_path)],
            )

        # Summary
        source_name = ctx.command_path
        result = statemachine.StringList()

        ctx.meta["sphinx-click-env"] = self.env
        if parent is None:
            # Child contexts share this directive's metadata.
            ctx.meta['sphinx-click-hide-arguments'] = (
                'hide-arguments' in self.options
                or not self.env.config.sphinx_click_show_arguments
            )
        lines: Iterable[str]
        if hide_header:
            lines = ()
            if nested not in (NESTED_FULL, NESTED_NONE):
                result.append(f'.. program:: {ctx.command_path}', source_name)
                result.append('', source_name)
                lines = _format_subcommand_summary(ctx, commands)
        elif semantic_group:
            lines = _format_description(ctx)
        else:
            # At the depth limit, omit summaries of commands that will not be
            # expanded, just as with ':nested: full'.
            command_nested = nested
            if nested == NESTED_COMPLETE and maxdepth and current_depth >= maxdepth:
                command_nested = cast(NestedT, NESTED_FULL)
            lines = _format_command(ctx, command_nested, commands)

        for line in lines:
            LOG.debug(line)
            result.append(line, source_name)

        # MyST parses nested content as Markdown. Use its eval-rst fence for
        # the generated reStructuredText, leaving real RST states alone.
        myst = sys.modules.get('myst_parser.mocking')
        if myst is not None and isinstance(self.state, myst.MockState) and result:
            fence = '```'
            while any(line.lstrip().startswith(fence) for line in result):
                fence += '`'
            result = statemachine.StringList(
                [f'{fence}{{eval-rst}}', *result, fence], source=source_name
            )

        sphinx_nodes.nested_parse_with_titles(self.state, result, section)

        # Subcommands

        if nested in (NESTED_FULL, NESTED_COMPLETE) and (
            maxdepth == 0 or current_depth < maxdepth
        ):
            if isinstance(command, click.CommandCollection):
                for source in command.sources:
                    section.extend(
                        self._generate_nodes(
                            source.name,
                            source,
                            parent=ctx,
                            nested=nested,
                            semantic_group=True,
                            maxdepth=maxdepth,
                            current_depth=current_depth,
                        )
                    )
            else:
                for subcommand_name, subcommand in _filter_commands(ctx, commands):
                    parent = ctx if not semantic_group else ctx.parent
                    section.extend(
                        self._generate_nodes(
                            subcommand_name,
                            subcommand,
                            parent=parent,
                            nested=nested,
                            maxdepth=maxdepth,
                            current_depth=current_depth + 1,
                        )
                    )

        if hide_header:
            if nested == NESTED_FULL:
                return [
                    node for node in section.children if isinstance(node, nodes.section)
                ]
            if not section.children:
                return []

        return [section]

    def run(self) -> Sequence[nodes.Element]:
        self.env = self.state.document.settings.env

        command = self._load_module(self.arguments[0])

        if 'prog' not in self.options:
            raise self.error(':prog: must be specified')

        prog_name = self.options['prog']
        show_nested = 'show-nested' in self.options
        nested = self.options.get('nested')

        if show_nested:
            if nested:
                raise self.error(
                    "':nested:' and ':show-nested:' are mutually exclusive"
                )
            else:
                warnings.warn(
                    "':show-nested:' is deprecated; use ':nested: full'",
                    DeprecationWarning,
                )
                nested = NESTED_FULL if show_nested else NESTED_SHORT

        commands = None
        if self.options.get('commands'):
            commands = [
                command.strip() for command in self.options['commands'].split(',')
            ]

        return self._generate_nodes(
            prog_name,
            command,
            None,
            nested,
            commands,
            maxdepth=self.options.get('maxdepth', 0),
            hide_header='hide-header' in self.options,
        )


def setup(app: application.Sphinx) -> dict[str, Any]:
    # Need autodoc to support mocking modules
    app.setup_extension('sphinx.ext.autodoc')
    app.add_directive('click', ClickDirective)

    app.add_event("sphinx-click-process-description")
    app.add_event("sphinx-click-process-usage")
    app.add_event("sphinx-click-process-options")
    app.add_event("sphinx-click-process-arguments")
    app.add_event("sphinx-click-process-envvars")
    app.add_event("sphinx-click-process-epilog")
    app.add_config_value(
        'sphinx_click_mock_imports', lambda config: config.autodoc_mock_imports, 'env'
    )
    app.add_config_value('sphinx_click_show_argument_labels', True, 'env', bool)
    app.add_config_value('sphinx_click_show_arguments', True, 'env', bool)

    return {
        'parallel_read_safe': True,
        'parallel_write_safe': True,
    }
