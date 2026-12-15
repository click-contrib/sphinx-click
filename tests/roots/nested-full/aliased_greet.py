"""The greet example taken from the README."""

import click


@click.group()
def greet():
    """A sample command group."""
    pass


@click.command()
@click.argument('user', envvar='USER')
def hello(user):
    """Greet a user."""
    click.echo('Hello %s' % user)


greet.add_command(hello, name='bonjour')


@greet.command()
def world():
    """Greet the world."""
    click.echo('Hello world!')
