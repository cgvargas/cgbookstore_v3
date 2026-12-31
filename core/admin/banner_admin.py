from django import forms
from django.db import models
from django.contrib import admin
from django.utils.html import format_html
from django.utils.safestring import mark_safe
from django.utils import timezone
from core.models import Banner


from core.admin.image_rights_admin import ImageRightsRecordInline
from core.services.image_rights_service import ImageRightsAuditService


@admin.register(Banner)
class BannerAdmin(admin.ModelAdmin):
    """Administração de Banners da Home."""

    inlines = [ImageRightsRecordInline]

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        ImageRightsAuditService.audit_model_admin_save(request, obj)

    formfield_overrides = {
        models.CharField: {'widget': forms.TextInput(attrs={'type': 'text'})}
    }

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == 'text_color':
            kwargs['widget'] = forms.TextInput(attrs={'type': 'color', 'style': 'height:38px; width:80px; padding:2px; cursor:pointer;'})
        return super().formfield_for_dbfield(db_field, request, **kwargs)

    list_display = [
        'title',
        'order',
        'image_preview',
        'status_badge',
        'visibility_period',
        'statistics',
        'active'
    ]
    list_filter = [
        'active',
        'created_at',
        'start_date',
        'end_date'
    ]
    search_fields = [
        'title',
        'subtitle',
        'description'
    ]
    readonly_fields = [
        'created_at',
        'updated_at',
        'views_count',
        'clicks_count',
        'image_preview',
        'ctr_display'
    ]
    list_editable = ['order', 'active']
    list_display_links = ['title']
    date_hierarchy = 'created_at'

    fieldsets = (
        ('Informações Básicas', {
            'fields': (
                'title',
                'subtitle',
                'description'
            )
        }),
        ('Mídia (Imagem ou Vídeo)', {
            'fields': (
                'video_file',
                'image',
                'image_preview'
            ),
            'description': 'Se um vídeo for selecionado, ele assume o fundo principal. A imagem entra como fallback automático.'
        }),
        ('Posicionamento da Imagem', {
            'fields': (
                ('image_position_vertical', 'image_position_horizontal'),
            ),
            'description': 'Controle onde a imagem é posicionada dentro do banner'
        }),
        ('Efeitos Visuais', {
            'fields': (
                'text_color',
                'overlay_opacity',
                ('blur_edges', 'blur_intensity'),
            ),
            'description': (
                'Cor dos Textos: Escolha a cor do título, subtítulo e descrição do banner.<br>'
                'Overlay: Escurecimento sobre a imagem (0.0-1.0, recomendado: 0.2-0.4)<br>'
                'Desfoque: Aplica fade gradual nas bordas superior e inferior (80-150px)'
            )
        }),
        ('Link de Ação', {
            'fields': (
                'link_url',
                'link_text',
                'open_in_new_tab'
            ),
            'description': 'Configure o link para onde o usuário será direcionado ao clicar no banner'
        }),
        ('Configurações de Exibição', {
            'fields': (
                'order',
                'active',
                'height'
            ),
            'description': 'Controle a ordem, status e altura do banner (estilo Crunchyroll: 700-900px)'
        }),
        ('Período de Exibição', {
            'fields': (
                'start_date',
                'end_date'
            ),
            'description': 'Deixe vazio para exibir imediatamente e indefinidamente'
        }),
        ('Estatísticas', {
            'classes': ('collapse',),
            'fields': (
                'views_count',
                'clicks_count',
                'ctr_display'
            )
        }),
        ('Timestamps', {
            'classes': ('collapse',),
            'fields': (
                'created_at',
                'updated_at'
            )
        })
    )

    def _get_media_url(self, field_file):
        """Retorna a URL segura de um campo de mídia ou None se indisponível."""
        if not field_file or not getattr(field_file, 'name', ''):
            return None
        try:
            return field_file.url
        except Exception:
            return None

    def _placeholder_html(self, label="Sem imagem"):
        """Placeholder visual claro para banners sem mídia ou com falha de carregamento."""
        return format_html(
            '<span style="display: inline-flex; align-items: center; justify-content: center; '
            'width: 150px; height: 60px; border-radius: 8px; background: #1e293b; '
            'border: 1px dashed #64748b; color: #cbd5e1; font-size: 11px; font-weight: 600; '
            'text-align: center; padding: 4px 8px;">🖼️ {}</span>',
            label,
        )

    def image_preview(self, obj):
        """Preview da mídia do banner com fallback para placeholder claro."""
        image_url = self._get_media_url(obj.image)
        video_url = self._get_media_url(obj.video_file)

        if video_url and image_url:
            return format_html(
                '<div style="position: relative; display: inline-block; width: 150px; height: 60px; '
                'border-radius: 8px; overflow: hidden; background: #0f172a; box-shadow: 0 2px 8px rgba(0,0,0,0.15);">'
                '<img src="{}" alt="{}" style="width: 150px; height: 60px; object-fit: cover; display: block;" '
                'onerror="this.style.display=\'none\';this.nextElementSibling.style.display=\'inline-flex\';" />'
                '<span style="display: none; align-items: center; justify-content: center; width: 150px; height: 60px; '
                'color: #cbd5e1; font-size: 11px; font-weight: 600;">🎬 Vídeo MP4</span>'
                '<span style="position: absolute; bottom: 4px; right: 4px; background: rgba(15,23,42,0.82); '
                'color: #fff; font-size: 10px; padding: 1px 6px; border-radius: 4px;">▶ Vídeo</span>'
                '</div>',
                image_url,
                obj.title,
            )
        if video_url:
            return format_html(
                '<div style="position: relative; display: inline-block; width: 150px; height: 60px; '
                'border-radius: 8px; overflow: hidden; background: #0f172a; border: 1px solid #334155;">'
                '<video src="{}" preload="metadata" muted loop '
                'style="width: 150px; height: 60px; object-fit: cover; display: block;"></video>'
                '<span style="position: absolute; bottom: 4px; right: 4px; background: rgba(15,23,42,0.85); '
                'color: #fff; font-size: 10px; padding: 1px 6px; border-radius: 4px;">▶ Vídeo</span>'
                '</div>',
                video_url,
            )
        if image_url:
            return format_html(
                '<img src="{}" alt="{}" style="width: 150px; height: 60px; object-fit: cover; '
                'border-radius: 8px; background: #1e293b; box-shadow: 0 2px 8px rgba(0,0,0,0.12); display: block;" '
                'onerror="this.style.display=\'none\';this.nextElementSibling.style.display=\'inline-flex\';" />'
                '<span style="display: none; align-items: center; justify-content: center; '
                'width: 150px; height: 60px; border-radius: 8px; background: #1e293b; '
                'border: 1px dashed #64748b; color: #cbd5e1; font-size: 11px; font-weight: 600;">🖼️ Indisponível</span>',
                image_url,
                obj.title,
            )
        return self._placeholder_html("Sem imagem")

    image_preview.short_description = "Preview"

    def status_badge(self, obj):
        """Badge colorida indicando o status do banner."""
        if not obj.active:
            return mark_safe(
                '<span style="background-color: #dc3545; color: white; padding: 4px 12px; border-radius: 12px; font-size: 11px; font-weight: bold;">INATIVO</span>'
            )

        if obj.is_visible():
            return mark_safe(
                '<span style="background-color: #28a745; color: white; padding: 4px 12px; border-radius: 12px; font-size: 11px; font-weight: bold;">✓ VISÍVEL</span>'
            )
        else:
            now = timezone.now()
            if obj.start_date and now < obj.start_date:
                return mark_safe(
                    '<span style="background-color: #ffc107; color: #000; padding: 4px 12px; border-radius: 12px; font-size: 11px; font-weight: bold;">⏳ AGENDADO</span>'
                )
            elif obj.end_date and now > obj.end_date:
                return mark_safe(
                    '<span style="background-color: #6c757d; color: white; padding: 4px 12px; border-radius: 12px; font-size: 11px; font-weight: bold;">EXPIRADO</span>'
                )

        return mark_safe(
            '<span style="background-color: #6c757d; color: white; padding: 4px 12px; border-radius: 12px; font-size: 11px; font-weight: bold;">-</span>'
        )

    status_badge.short_description = "Status"

    def visibility_period(self, obj):
        """Exibe o período de visibilidade do banner."""
        if not obj.start_date and not obj.end_date:
            return "Sempre visível"

        parts = []
        if obj.start_date:
            parts.append(f"De: {obj.start_date.strftime('%d/%m/%Y %H:%M')}")
        else:
            parts.append("De: Imediatamente")

        if obj.end_date:
            parts.append(f"Até: {obj.end_date.strftime('%d/%m/%Y %H:%M')}")
        else:
            parts.append("Até: Indefinidamente")

        return mark_safe('<br>'.join(parts))

    visibility_period.short_description = "Período"

    def statistics(self, obj):
        """Exibe estatísticas do banner."""
        ctr = obj.get_ctr()

        return format_html(
            '<div style="line-height: 1.6;">'
            '<strong>👁️ {}</strong> visualizações<br>'
            '<strong>🖱️ {}</strong> cliques<br>'
            '<strong>📊 {}%</strong> CTR'
            '</div>',
            obj.views_count,
            obj.clicks_count,
            ctr
        )

    statistics.short_description = "Estatísticas"

    def ctr_display(self, obj):
        """Exibe CTR formatado."""
        ctr = obj.get_ctr()
        return f"{ctr}%"

    ctr_display.short_description = "CTR (Click-Through Rate)"

    # Actions
    actions = [
        'activate_banners',
        'deactivate_banners',
        'reset_statistics'
    ]

    @admin.action(description="✓ Ativar Banners", permissions=('change',))
    def activate_banners(self, request, queryset):
        """Ativa banners selecionados."""
        updated = queryset.update(active=True)
        self.message_user(request, f'{updated} banner(s) ativado(s).')

    @admin.action(description="✗ Desativar Banners", permissions=('change',))
    def deactivate_banners(self, request, queryset):
        """Desativa banners selecionados."""
        updated = queryset.update(active=False)
        self.message_user(request, f'{updated} banner(s) desativado(s).')

    @admin.action(description="🔄 Resetar Estatísticas", permissions=('change',))
    def reset_statistics(self, request, queryset):
        """Reseta estatísticas dos banners selecionados."""
        updated = queryset.update(views_count=0, clicks_count=0)
        self.message_user(request, f'Estatísticas de {updated} banner(s) resetadas.')
