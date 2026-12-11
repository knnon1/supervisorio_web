"""{% estatico 'arquivo' %}: como {% static %}, com ?v=<data do arquivo>.

Assim o navegador baixa de novo o JS/CSS sempre que o arquivo muda, em vez de
usar uma copia antiga guardada em cache."""
import os

from django import template
from django.contrib.staticfiles import finders
from django.templatetags.static import static

register = template.Library()


@register.simple_tag
def estatico(caminho):
    url = static(caminho)
    arquivo = finders.find(caminho)
    if arquivo:
        url += f"?v={int(os.path.getmtime(arquivo))}"
    return url
