# core/views/copyright_views.py
"""
Views para a Dashboard Administrativa de Auditoria de Direitos Autorais de Imagens,
Mapa de Conformidade de Ativos Visuais por Modelo,
Pesquisa Assistida e Pré-preenchimento (Fase 3A)
e para o Acesso Seguro/Protegido aos Documentos de Autorização.
"""

from django.contrib.contenttypes.models import ContentType
from django.http import HttpResponse, Http404, FileResponse, JsonResponse
from django.shortcuts import render, get_object_or_404
from django.db import models
from core.models.image_rights import ImageRightsRecord
from core.models.copyright_takedown import CopyrightTakedownRequest
from core.models.image_rights_audit_log import ImageRightsAuditLog
from core.services.image_rights_service import ImageRightsAuditService
from core.services.image_rights_audit_queue_service import ImageRightsAuditQueueService
from core.utils.admin_permissions import staff_permission_required


@staff_permission_required('core.view_imagerightsrecord', 'core.change_imagerightsrecord', require_all=False)
def copyright_audit_dashboard(request):
    """
    Dashboard Corporativa de Auditoria de Direitos Autorais e Governança de Ativos Visuais.
    Calcula:
    1. Taxa de Atribuição e Procedência (%)
    2. Taxa de Comprovação Jurídica (%)
    3. Fila de Pendências e Tabela de Registros com links diretos para correção.
    4. Painel de Contestações, Notificações e Procedimentos de Takedown.
    """
    total_records = ImageRightsRecord.objects.count()

    # 1. Filtros e Indicadores de Estado de Auditoria
    not_audited_count = ImageRightsRecord.objects.filter(audit_status='not_audited').count()
    under_review_count = ImageRightsRecord.objects.filter(audit_status='under_review').count()
    regularized_count = ImageRightsRecord.objects.filter(audit_status='regularized').count()
    pending_audit_count = ImageRightsRecord.objects.filter(audit_status='pending').count()
    contested_count = ImageRightsRecord.objects.filter(audit_status='contested').count()
    restricted_count = ImageRightsRecord.objects.filter(audit_status='restricted').count()

    # 2. Métricas e Painel de Contestações e Notificações (Takedowns)
    total_takedowns = CopyrightTakedownRequest.objects.count()
    open_takedowns_count = CopyrightTakedownRequest.objects.filter(
        status__in=['received', 'under_review', 'awaiting_information', 'temporarily_suspended']
    ).count()
    takedown_under_review_count = CopyrightTakedownRequest.objects.filter(status='under_review').count()
    takedown_awaiting_info_count = CopyrightTakedownRequest.objects.filter(status='awaiting_information').count()
    takedown_suspended_count = CopyrightTakedownRequest.objects.filter(status='temporarily_suspended').count()
    takedown_resolved_keep_count = CopyrightTakedownRequest.objects.filter(status='resolved_keep').count()
    takedown_resolved_removed_count = CopyrightTakedownRequest.objects.filter(status='resolved_removed').count()
    takedown_rejected_count = CopyrightTakedownRequest.objects.filter(status='rejected').count()

    active_takedowns = CopyrightTakedownRequest.objects.filter(
        status__in=['received', 'under_review', 'awaiting_information', 'temporarily_suspended']
    ).select_related('image_rights_record', 'image_rights_record__content_type').order_by('-received_at')[:15]

    # Distribuição por Estado de Auditoria
    audit_status_distribution = []
    for code, label in ImageRightsRecord.AUDIT_STATUS_CHOICES:
        count = ImageRightsRecord.objects.filter(audit_status=code).count()
        if count > 0:
            audit_status_distribution.append({'code': code, 'label': label, 'count': count})

    records_with_license = ImageRightsRecord.objects.exclude(license_type='')
    unlicensed_records = ImageRightsRecord.objects.filter(license_type='')
    ai_generated_records = ImageRightsRecord.objects.filter(is_ai_generated=True)
    records_with_doc = ImageRightsRecord.objects.exclude(permission_document='')

    # Distribuição por Licença / Procedência
    license_distribution = []
    for code, label in ImageRightsRecord.LICENSE_CHOICES:
        count = ImageRightsRecord.objects.filter(license_type=code).count()
        if count > 0:
            license_distribution.append({'code': code, 'label': label, 'count': count})
    
    # Adicionar sem licença
    if unlicensed_records.exists():
        license_distribution.append({'code': '', 'label': '⚠️ Sem Licença Informada', 'count': unlicensed_records.count()})

    # Distribuição por Finalidade do Uso
    purpose_distribution = []
    for code, label in ImageRightsRecord.PURPOSE_CHOICES:
        count = ImageRightsRecord.objects.filter(usage_purpose=code).count()
        if count > 0:
            purpose_distribution.append({'code': code, 'label': label, 'count': count})

    # Distribuição por Fundamento Jurídico
    legal_basis_distribution = []
    for code, label in ImageRightsRecord.LEGAL_BASIS_CHOICES:
        count = ImageRightsRecord.objects.filter(legal_basis=code).count()
        if count > 0:
            legal_basis_distribution.append({'code': code, 'label': label, 'count': count})

    # Registros com Especificações de Dimensão / Resolução Auditadas
    records_with_specs_count = ImageRightsRecord.objects.exclude(display_dimensions='').count()

    # 3. Cálculo da Taxa de Atribuição e Procedência (%) e Comprovação Jurídica
    valid_attribution_count = 0
    valid_legal_proof_count = 0

    all_records = list(ImageRightsRecord.objects.select_related('content_type').all())
    pending_records = []

    for rec in all_records:
        has_attribution = False
        has_legal_proof = False
        issues = []

        # Regra de Atribuição e Procedência (TASL)
        author_identifier = rec.creator_name or rec.credit_name
        if rec.license_type or rec.legal_basis:
            if rec.license_type == 'cc':
                if author_identifier and rec.source_url and rec.license_url:
                    has_attribution = True
                else:
                    if not rec.license_url:
                        issues.append("CC sem URL oficial da Licença")
                    if not rec.source_url:
                        issues.append("CC sem URL da Fonte original")
                    if not author_identifier:
                        issues.append("CC sem indicação de criador/autor")
            elif rec.license_type == 'own' or rec.legal_basis == 'own_production':
                has_attribution = True
            elif rec.license_type == 'licensed' or rec.legal_basis == 'express_consent':
                if author_identifier or rec.rights_holder_name or rec.licensor_name:
                    has_attribution = True
                else:
                    issues.append("Licença/Autorização sem titular, licenciante ou criador identificado")
            elif rec.license_type == 'public_domain' or rec.legal_basis == 'public_domain':
                if author_identifier or rec.source_url:
                    has_attribution = True
                else:
                    issues.append("Domínio Público sem autor ou fonte")
            elif rec.legal_basis == 'fair_use_art46':
                if author_identifier or rec.source_url:
                    has_attribution = True
                else:
                    issues.append("Limitação legal (Art. 46) sem indicação de criador/autor ou fonte")
            elif rec.license_type in ['publisher', 'amazon', 'google_books', 'open_library', 'wikimedia']:
                if author_identifier or rec.source_url:
                    has_attribution = True
                else:
                    issues.append("Origem de catálogo/plataforma sem criador ou fonte")
            elif author_identifier or rec.source_url:
                has_attribution = True

        if has_attribution:
            valid_attribution_count += 1

        # Regra de Comprovação Jurídica / Governança
        if rec.audit_status == 'contested':
            has_legal_proof = False
            issues.append("Ativo formalmente contestado ou sob disputa de direitos autorais")
        elif rec.audit_status == 'restricted':
            has_legal_proof = False
            issues.append("Uso suspenso ou restrito administrativamente")
        elif rec.audit_status == 'not_audited':
            has_legal_proof = False
            issues.append("Registro cadastrado mas ainda não auditado administrativamente")
        elif rec.audit_status == 'under_review':
            has_legal_proof = False
            issues.append("Registro em análise documental/jurídica")
        elif rec.audit_status == 'pending':
            has_legal_proof = False
            issues.append("Pendente de documentação de suporte")
        elif rec.audit_status == 'regularized':
            # Avaliar conformidade documental do registro regularizado
            if rec.license_type == 'own' or rec.legal_basis == 'own_production':
                has_legal_proof = True
            elif rec.legal_basis == 'express_consent':
                if rec.permission_document or rec.usage_notes:
                    has_legal_proof = True
                else:
                    issues.append("Autorização expressa sem documento ou observação interna comprobatória")
            elif rec.license_type == 'licensed':
                if rec.permission_document or rec.usage_notes:
                    has_legal_proof = True
                else:
                    issues.append("Licença comercial sem documento comprobatório ou observação interna")
            elif rec.license_type == 'cc' or rec.legal_basis == 'creative_commons':
                if rec.license_url and rec.source_url:
                    has_legal_proof = True
                else:
                    issues.append("Creative Commons com pendência de URL da licença ou fonte")
            elif rec.license_type == 'public_domain' or rec.legal_basis == 'public_domain':
                if rec.source_url or rec.usage_notes:
                    has_legal_proof = True
                else:
                    issues.append("Domínio público sem indicação de fonte ou fundamentação")
            elif rec.legal_basis == 'amazon_affiliate_terms':
                has_legal_proof = True
            elif rec.legal_basis == 'fair_use_art46':
                # Limitação legal analisada (Art. 46): justificativa jurídica registrada pelo administrador
                if not rec.usage_purpose:
                    issues.append("Limitação legal (Art. 46) sem finalidade de uso especificada")
                if not author_identifier and not rec.source_url:
                    issues.append("Limitação legal (Art. 46) sem indicação de criador/autor ou origem")
                if rec.usage_purpose and (author_identifier or rec.source_url):
                    has_legal_proof = True
            elif rec.license_type in ['publisher', 'amazon', 'google_books', 'open_library', 'wikimedia']:
                issues.append("Procedência de catálogo/plataforma registrada sem documento de licença ou fundamento jurídico complementar")

        if has_legal_proof:
            valid_legal_proof_count += 1

        # Adicionar à fila de pendências
        if issues or (not rec.license_type and not rec.legal_basis) or rec.audit_status in ['contested', 'restricted', 'not_audited', 'pending', 'under_review']:
            obj_name = rec.work_title or f"{rec.content_type.model.title()} #{rec.object_id}"
            pending_records.append({
                'record': rec,
                'obj_name': obj_name,
                'issues': issues
            })

    attribution_rate = round((valid_attribution_count / total_records * 100), 1) if total_records > 0 else 100.0
    legal_proof_rate = round((valid_legal_proof_count / total_records * 100), 1) if total_records > 0 else 100.0

    # 4. Métricas de Procedência Técnica e Rastreabilidade Externa
    auto_imported_count = ImageRightsRecord.objects.filter(is_auto_imported=True).count()
    auto_imported_not_audited = ImageRightsRecord.objects.filter(is_auto_imported=True, audit_status='not_audited').count()
    auto_imported_regularized = ImageRightsRecord.objects.filter(is_auto_imported=True, audit_status='regularized').count()
    
    provenance_google_count = ImageRightsRecord.objects.filter(provenance_provider='google_books').count()
    provenance_openlibrary_count = ImageRightsRecord.objects.filter(provenance_provider='open_library').count()
    provenance_unsplash_count = ImageRightsRecord.objects.filter(provenance_provider='unsplash').count()
    provenance_wikimedia_count = ImageRightsRecord.objects.filter(provenance_provider='wikimedia').count()
    provenance_other_count = ImageRightsRecord.objects.exclude(
        provenance_provider__in=['', 'google_books', 'open_library', 'unsplash', 'wikimedia']
    ).count()

    # 5. Trilha Histórica de Auditoria Recente
    recent_audit_logs = ImageRightsAuditLog.objects.select_related(
        'image_rights_record', 'image_rights_record__content_type', 'performed_by', 'takedown_request'
    ).order_by('-created_at', '-id')[:20]

    context = {
        'total_records': total_records,
        'not_audited_count': not_audited_count,
        'under_review_count': under_review_count,
        'regularized_count': regularized_count,
        'pending_audit_count': pending_audit_count,
        'contested_count': contested_count,
        'restricted_count': restricted_count,
        'unlicensed_count': unlicensed_records.count(),
        'ai_generated_count': ai_generated_records.count(),
        'with_doc_count': records_with_doc.count(),
        'records_with_specs_count': records_with_specs_count,
        'attribution_rate': attribution_rate,
        'legal_proof_rate': legal_proof_rate,
        'audit_status_distribution': audit_status_distribution,
        'license_distribution': license_distribution,
        'purpose_distribution': purpose_distribution,
        'legal_basis_distribution': legal_basis_distribution,
        'pending_records': pending_records[:100],
        'pending_total': len(pending_records),
        # Dados de Contestações / Takedown
        'total_takedowns': total_takedowns,
        'open_takedowns_count': open_takedowns_count,
        'takedown_under_review_count': takedown_under_review_count,
        'takedown_awaiting_info_count': takedown_awaiting_info_count,
        'takedown_suspended_count': takedown_suspended_count,
        'takedown_resolved_keep_count': takedown_resolved_keep_count,
        'takedown_resolved_removed_count': takedown_resolved_removed_count,
        'takedown_rejected_count': takedown_rejected_count,
        'active_takedowns': active_takedowns,
        # Trilha Histórica de Auditoria
        'recent_audit_logs': recent_audit_logs,
        'total_audit_logs': ImageRightsAuditLog.objects.count(),
        # Métricas de Procedência Técnica
        'auto_imported_count': auto_imported_count,
        'auto_imported_not_audited': auto_imported_not_audited,
        'auto_imported_regularized': auto_imported_regularized,
        'provenance_google_count': provenance_google_count,
        'provenance_openlibrary_count': provenance_openlibrary_count,
        'provenance_unsplash_count': provenance_unsplash_count,
        'provenance_wikimedia_count': provenance_wikimedia_count,
        'provenance_other_count': provenance_other_count,
        # KPIs da Fila Operacional Inteligente (Fase 2)
        'queue_kpis': ImageRightsAuditQueueService.get_queue_summary_kpis(),
    }

    return render(request, 'admin/copyright_audit.html', context)


@staff_permission_required('core.view_imagerightsrecord', 'core.change_imagerightsrecord', require_all=False)
def copyright_audit_queue(request):
    """
    Fila Inteligente e Priorizada de Auditoria de Direitos Autorais de Imagens (Fase 2).
    Permite aos administradores auditar eficientemente ativos visuais organizados por score e prioridade.
    """
    from core.services.image_rights_audit_queue_service import ImageRightsAuditQueueService
    from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger

    filters = {
        'priority': request.GET.get('priority', ''),
        'audit_status': request.GET.get('audit_status', ''),
        'public_display': request.GET.get('public_display', ''),
        'provider': request.GET.get('provider', ''),
        'is_auto_imported': request.GET.get('is_auto_imported', ''),
        'has_document': request.GET.get('has_document', ''),
        'has_takedown': request.GET.get('has_takedown', ''),
        'has_creator': request.GET.get('has_creator', ''),
        'has_rights_holder': request.GET.get('has_rights_holder', ''),
        'has_license': request.GET.get('has_license', ''),
        'has_divergence': request.GET.get('has_divergence', ''),
        'content_type_id': request.GET.get('content_type', ''),
        'image_field_name': request.GET.get('image_field', ''),
        'show_all': request.GET.get('show_all', ''),
    }
    search_query = request.GET.get('q', '').strip()
    order_by = request.GET.get('order_by', '-priority')
    page_num = request.GET.get('page', 1)

    all_evaluated_items = ImageRightsAuditQueueService.get_queue_queryset(
        filters=filters,
        search_query=search_query,
        order_by=order_by
    )

    paginator = Paginator(all_evaluated_items, 25)

    try:
        page_obj = paginator.page(page_num)
    except PageNotAnInteger:
        page_obj = paginator.page(1)
    except EmptyPage:
        page_obj = paginator.page(paginator.num_pages)

    # Opções para Dropdowns de Filtro
    content_types = ContentType.objects.filter(
        id__in=ImageRightsRecord.objects.values_list('content_type_id', flat=True).distinct()
    ).order_by('model')

    distinct_fields = ImageRightsRecord.objects.values_list('image_field_name', flat=True).distinct().order_by('image_field_name')
    queue_kpis = ImageRightsAuditQueueService.get_queue_summary_kpis()

    context = {
        'page_obj': page_obj,
        'queue_items': page_obj.object_list,
        'total_items': len(all_evaluated_items),
        'filters': filters,
        'search_query': search_query,
        'order_by': order_by,
        'queue_kpis': queue_kpis,
        'content_types': content_types,
        'distinct_fields': distinct_fields,
        'priority_choices': [
            ('critical', '🔴 Crítica'),
            ('high', '🟠 Alta'),
            ('medium', '🟡 Média'),
            ('low', '🟢 Baixa'),
        ],
        'audit_status_choices': ImageRightsRecord.AUDIT_STATUS_CHOICES,
        'provider_choices': ImageRightsRecord.PROVENANCE_PROVIDER_CHOICES,
    }
    return render(request, 'admin/copyright_audit_queue.html', context)


@staff_permission_required('core.view_imagerightsrecord', 'core.change_imagerightsrecord', require_all=False)
def copyright_assisted_audit(request, record_id):
    """
    Auditoria Assistida Simples de Direitos Autorais de Imagens (Fase 2 - Prompt 2).
    Apresenta de forma limpa, direta e descomplicada a procedência, o status,
    a pendência principal e a próxima ação sugerida para orientar a decisão humana.
    Inclui integração com Pesquisa Assistida (Fase 3A).
    """
    from django.http import Http404
    from core.services.image_rights_audit_queue_service import ImageRightsAuditQueueService
    from core.models.image_rights_research import ImageRightsResearchResult

    audit_data = ImageRightsAuditQueueService.get_assisted_audit_data(record_id)
    if not audit_data:
        raise Http404("Registro de direitos autorais de imagem não encontrado.")

    # Pesquisa Assistida (Fase 3A): carregar último resultado reutilizável
    latest_research = ImageRightsResearchResult.objects.filter(
        image_rights_record_id=record_id,
        status__in=['completed', 'partial'],
    ).order_by('-researched_at').first()

    context = {
        'data': audit_data,
        'record': audit_data['record'],
        'item': audit_data['item'],
        'primary_reason': audit_data['primary_reason'],
        'other_reasons': audit_data['other_reasons'],
        'image_url': audit_data['image_url'],
        'has_safe_image': audit_data['has_safe_image'],
        'active_takedown': audit_data['active_takedown'],
        'is_info_complete': audit_data['is_info_complete'],
        'prev_id': audit_data['prev_id'],
        'next_id': audit_data['next_id'],
        'sanitized_metadata': audit_data['sanitized_metadata'],
        # Fase 3A
        'latest_research': latest_research,
    }
    return render(request, 'admin/copyright_assisted_audit.html', context)


@staff_permission_required('core.view_imagerightsrecord', 'core.change_imagerightsrecord', require_all=False)
def copyright_compliance_map(request):
    """
    Página do Mapa de Conformidade de Ativos Visuais.
    Calcula o percentual de conformidade de cada modelo da aplicação.
    Usa ImageRightsAuditService.get_auditable_models() como fonte centralizada.
    """
    models_to_audit = ImageRightsAuditService.get_auditable_models()
    compliance_map = []

    for m in models_to_audit:
        stats = ImageRightsAuditService.get_model_compliance_stats(m)
        compliance_map.append(stats)

    context = {
        'compliance_map': compliance_map,
    }
    return render(request, 'admin/copyright_compliance_map.html', context)


@staff_permission_required('core.view_imagerightsrecord', 'core.change_imagerightsrecord', require_all=False)
def protected_copyright_document_download(request, record_id):
    """
    View de Acesso Privado aos Documentos de Autorização/Contratos.
    Requer autenticação de staff. Não expõe o arquivo publicamente.
    """
    record = get_object_or_404(ImageRightsRecord, pk=record_id)

    if not record.permission_document:
        raise Http404("Documento de autorização não cadastrado para este registro.")

    file_handle = record.permission_document
    try:
        response = FileResponse(file_handle.open('rb'))
        response['Content-Disposition'] = f'inline; filename="{file_handle.name.split("/")[-1]}"'
        return response
    except Exception as e:
        raise Http404(f"Erro ao abrir arquivo de autorização: {e}")


@staff_permission_required('core.view_copyrighttakedownrequest', 'core.change_copyrighttakedownrequest', require_all=False)
def protected_takedown_document_download(request, takedown_id):
    """
    View de Acesso Privado aos Documentos Probatórios de Contestações e Notificações de Takedown.
    Requer autenticação de staff. Não expõe o arquivo publicamente.
    """
    takedown = get_object_or_404(CopyrightTakedownRequest, pk=takedown_id)

    if not takedown.evidence_document:
        raise Http404("Documento comprobatório não cadastrado para esta ocorrência.")

    file_handle = takedown.evidence_document
    try:
        response = FileResponse(file_handle.open('rb'))
        response['Content-Disposition'] = f'inline; filename="{file_handle.name.split("/")[-1]}"'
        return response
    except Exception as e:
        raise Http404(f"Erro ao abrir documento comprobatório de contestação: {e}")


# ================================================================
# FASE 3A — PESQUISA ASSISTIDA E PRÉ-PREENCHIMENTO
# ================================================================

@staff_permission_required('core.change_imagerightsrecord')
def copyright_research_start(request, record_id):
    """
    Dispara pesquisa assistida para um ImageRightsRecord (POST).
    Redireciona de volta para a Auditoria Assistida com o resultado.

    NÃO altera audit_status, public_display_allowed ou legal_basis.
    NÃO cria ImageRightsAuditLog.
    """
    from django.shortcuts import redirect
    from core.services.image_rights_research_service import ImageRightsResearchService

    if request.method != 'POST':
        raise Http404("Método não permitido.")

    record = get_object_or_404(ImageRightsRecord, pk=record_id)

    # Verificar se deve forçar nova pesquisa ou reutilizar
    force_new = request.POST.get('force_new', '') == '1'

    if force_new:
        research = ImageRightsResearchService.perform_research(record_id, request.user)
    else:
        research = ImageRightsResearchService.get_or_create_research(record_id, request.user)

    return redirect('copyright_assisted_audit', record_id=record_id)


@staff_permission_required('core.change_imagerightsrecord')
def copyright_research_apply(request, record_id):
    """
    Aplica uma sugestão individual confirmada pelo administrador (POST).

    NUNCA altera audit_status, public_display_allowed ou legal_basis.
    Registra a alteração no histórico via ImageRightsHistoryService.
    """
    from core.services.image_rights_research_service import ImageRightsResearchService

    if request.method != 'POST':
        return JsonResponse({'success': False, 'message': 'Método não permitido.'}, status=405)

    field_name = request.POST.get('field_name', '').strip()
    value = request.POST.get('value', '').strip()

    if not field_name or not value:
        return JsonResponse({'success': False, 'message': 'Campo ou valor não informados.'}, status=400)

    result = ImageRightsResearchService.apply_suggestion(
        record_id=record_id,
        field_name=field_name,
        value=value,
        performed_by=request.user,
    )

    status_code = 200 if result['success'] else 400
    return JsonResponse(result, status=status_code)


@staff_permission_required('core.view_imagerightsrecord', 'core.change_imagerightsrecord', require_all=False)
def copyright_research_data(request, record_id):
    """
    Retorna dados do último resultado de pesquisa para renderização dinâmica (GET/AJAX).
    """
    from core.models.image_rights_research import ImageRightsResearchResult

    record = get_object_or_404(ImageRightsRecord, pk=record_id)

    latest_research = ImageRightsResearchResult.objects.filter(
        image_rights_record=record,
        status__in=['completed', 'partial'],
    ).order_by('-researched_at').first()

    if not latest_research:
        return JsonResponse({
            'has_research': False,
            'message': 'Nenhuma pesquisa realizada ainda.',
        })

    return JsonResponse({
        'has_research': True,
        'research_id': latest_research.pk,
        'status': latest_research.status,
        'status_display': latest_research.get_status_display(),
        'researched_at': latest_research.researched_at.isoformat() if latest_research.researched_at else None,
        'is_reusable': latest_research.is_reusable,
        'found_count': latest_research.found_count,
        'not_found_count': latest_research.not_found_count,
        'divergent_count': latest_research.divergent_count,
        'conflict_count': latest_research.conflict_count,
        'suggestions': latest_research.suggestions or [],
        'conflicts': latest_research.conflicts or [],
        'errors': latest_research.errors or [],
        'sources_consulted': latest_research.sources_consulted or [],
    })


# ================================================================
# FASE 3B — REUTILIZAÇÃO INTELIGENTE E AUDITORIA EM LOTE
# ================================================================

@staff_permission_required('core.view_imagerightsrecord', 'core.change_imagerightsrecord', require_all=False)
def copyright_batch_review_groups(request):
    """
    Lista administrativa limpa de grupos de revisão assistida semelhantes (Fase 3B).
    Identifica grupos determinísticos por editora ou por provedor técnico.
    """
    from core.services.image_rights_batch_review_service import ImageRightsBatchReviewService
    from django.core.paginator import Paginator, EmptyPage, PageNotAnInteger

    all_groups = ImageRightsBatchReviewService.get_review_groups()
    page_num = request.GET.get('page', 1)

    paginator = Paginator(all_groups, 15)
    try:
        page_obj = paginator.page(page_num)
    except PageNotAnInteger:
        page_obj = paginator.page(1)
    except EmptyPage:
        page_obj = paginator.page(paginator.num_pages)

    total_records_in_groups = sum(g['total_records'] for g in all_groups)
    total_eligible_in_groups = sum(g['eligible_count'] for g in all_groups)
    total_exceptions_in_groups = sum(g['exceptions_count'] for g in all_groups)

    context = {
        'page_obj': page_obj,
        'groups': page_obj.object_list,
        'total_groups': len(all_groups),
        'total_records_in_groups': total_records_in_groups,
        'total_eligible_in_groups': total_eligible_in_groups,
        'total_exceptions_in_groups': total_exceptions_in_groups,
    }
    return render(request, 'admin/copyright_batch_groups.html', context)


@staff_permission_required('core.view_imagerightsrecord', 'core.change_imagerightsrecord', require_all=False)
def copyright_batch_review_detail(request, group_key):
    """
    Tela de revisão detalhada de um grupo de ativos visuais semelhantes (Fase 3B).
    Apresenta informações comuns, tabela de registros com exceções destacadas e seleção de ações.
    """
    from core.services.image_rights_batch_review_service import ImageRightsBatchReviewService

    group_detail = ImageRightsBatchReviewService.get_group_detail(group_key)
    if not group_detail:
        raise Http404("Grupo de revisão em lote não encontrado.")

    context = {
        'detail': group_detail,
        'group_key': group_key,
        'group_info': group_detail['group_info'],
        'institutional_evidence': group_detail['institutional_evidence'],
        'records': group_detail['records'],
        'total_records': group_detail['total_records'],
        'eligible_count': group_detail['eligible_count'],
        'exceptions_count': group_detail['exceptions_count'],
    }
    return render(request, 'admin/copyright_batch_detail.html', context)


@staff_permission_required('core.change_imagerightsrecord')
def copyright_batch_review_preview(request, group_key):
    """
    Simula e apresenta o resumo das alterações propostas antes de qualquer persistência (POST).
    """
    from core.services.image_rights_batch_review_service import ImageRightsBatchReviewService

    if request.method != 'POST':
        raise Http404("Método não permitido.")

    selected_ids_raw = request.POST.getlist('selected_records')
    fields_to_apply = request.POST.getlist('fields_to_apply')

    selected_record_ids = []
    for raw_id in selected_ids_raw:
        try:
            selected_record_ids.append(int(raw_id))
        except (ValueError, TypeError):
            pass

    preview_result = ImageRightsBatchReviewService.preview_batch_update(
        group_key=group_key,
        selected_record_ids=selected_record_ids,
        fields_to_apply=fields_to_apply,
    )

    detail = ImageRightsBatchReviewService.get_group_detail(group_key)

    context = {
        'preview': preview_result,
        'group_key': group_key,
        'group_info': detail['group_info'] if detail else None,
        'selected_ids_csv': ",".join(str(i) for i in selected_record_ids),
        'fields_to_apply_csv': ",".join(fields_to_apply),
        'fields_to_apply': fields_to_apply,
    }
    return render(request, 'admin/copyright_batch_preview.html', context)


@staff_permission_required('core.change_imagerightsrecord')
def copyright_batch_review_apply(request, group_key):
    """
    Aplica as alterações confirmadas de forma atômica e segura em lote (POST).
    """
    from core.services.image_rights_batch_review_service import ImageRightsBatchReviewService

    if request.method != 'POST':
        raise Http404("Método não permitido.")

    # Suporta tanto IDs individuais quanto lista CSV
    selected_ids_raw = request.POST.getlist('selected_records')
    if not selected_ids_raw and request.POST.get('selected_ids_csv'):
        selected_ids_raw = request.POST.get('selected_ids_csv', '').split(',')

    fields_to_apply = request.POST.getlist('fields_to_apply')
    if not fields_to_apply and request.POST.get('fields_to_apply_csv'):
        fields_to_apply = request.POST.get('fields_to_apply_csv', '').split(',')

    selected_record_ids = []
    for raw_id in selected_ids_raw:
        try:
            val = int(str(raw_id).strip())
            selected_record_ids.append(val)
        except (ValueError, TypeError):
            pass

    clean_fields = [f.strip() for f in fields_to_apply if f.strip()]

    apply_result = ImageRightsBatchReviewService.apply_batch_update(
        group_key=group_key,
        selected_record_ids=selected_record_ids,
        fields_to_apply=clean_fields,
        performed_by=request.user,
    )

    detail = ImageRightsBatchReviewService.get_group_detail(group_key)

    context = {
        'result': apply_result,
        'group_key': group_key,
        'group_info': detail['group_info'] if detail else None,
    }
    return render(request, 'admin/copyright_batch_result.html', context)


@staff_permission_required('core.change_imagerightsrecord')
def copyright_batch_review_research(request, group_key):
    """
    Executa pesquisa inteligente unificada para os registros do grupo que necessitam de dados (POST).
    """
    from core.services.image_rights_batch_review_service import ImageRightsBatchReviewService
    from django.shortcuts import redirect
    from django.contrib import messages

    if request.method != 'POST':
        raise Http404("Método não permitido.")

    research_result = ImageRightsBatchReviewService.research_group_records(
        group_key=group_key,
        performed_by=request.user,
    )

    if research_result.get('success'):
        messages.success(request, research_result.get('message', 'Pesquisa do grupo concluída com sucesso.'))
    else:
        messages.error(request, research_result.get('message', 'Falha ao pesquisar grupo.'))

    return redirect('copyright_batch_review_detail', group_key=group_key)


