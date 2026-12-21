import asyncclick
import click


@click.group()
def sync_group():
    """Synchronous commands."""


@sync_group.command('hello')
@click.option('--color', type=click.Choice(['red', 'blue']), envvar='COLOR')
@click.argument('name', envvar='NAME')
def sync_hello(color, name):
    """Synchronous greeting."""
    raise AssertionError('Documentation must not execute callbacks')


@asyncclick.group()
async def async_group():
    """Asynchronous commands."""


@async_group.command('hello')
@asyncclick.option('--color', type=asyncclick.Choice(['red', 'blue']), envvar='COLOR')
@asyncclick.argument('name', envvar='NAME')
async def async_hello(color, name):
    """Asynchronous greeting."""
    raise AssertionError('Documentation must not execute callbacks')


sync_collection = click.CommandCollection(
    sources=[sync_group], help='Synchronous commands.'
)
async_collection = asyncclick.CommandCollection(
    sources=[async_group], help='Asynchronous commands.'
)
