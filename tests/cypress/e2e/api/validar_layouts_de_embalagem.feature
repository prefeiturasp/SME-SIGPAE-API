# language: pt
@layouts_de_embalagem
Funcionalidade: Validar layouts de embalagem por perfil
 
  @perfis_layouts_de_embalagem @perfil_coordenador_logistica
  Esquema do Cenario: Validar acesso de layouts de embalagem com perfil COORDENADOR_LOGISTICA
    Quando executo "<metodo>" em layouts de embalagem na rota "<rota>" com perfil "COORDENADOR_LOGISTICA"
    Entao layouts de embalagem retorna status <status>
    E layouts de embalagem valida o retorno para o perfil
    Exemplos:
      | metodo | rota | status |
      | GET | principal | 403 |
      | POST | principal | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PUT | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/ | 403 |
      | DELETE | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/codae-aprova-ou-solicita-correcao/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/fornecedor-realiza-correcao/ | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/download/00000000-0000-0000-0000-000000000000/ | 403 |
      | GET | dashboard/ | 403 |

  @perfis_layouts_de_embalagem @perfil_coordenador_codae_dilog_logistica
  Esquema do Cenario: Validar acesso de layouts de embalagem com perfil COORDENADOR_CODAE_DILOG_LOGISTICA
    Quando executo "<metodo>" em layouts de embalagem na rota "<rota>" com perfil "COORDENADOR_CODAE_DILOG_LOGISTICA"
    Entao layouts de embalagem retorna status <status>
    E layouts de embalagem valida o retorno para o perfil
    Exemplos:
      | metodo | rota | status |
      | GET | principal | 200 |
      | POST | principal | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/ | 404 |
      | PUT | 00000000-0000-0000-0000-000000000000/ | 404 |
      | PATCH | 00000000-0000-0000-0000-000000000000/ | 404 |
      | DELETE | 00000000-0000-0000-0000-000000000000/ | 404 |
      | PATCH | 00000000-0000-0000-0000-000000000000/codae-aprova-ou-solicita-correcao/ | 404 |
      | PATCH | 00000000-0000-0000-0000-000000000000/fornecedor-realiza-correcao/ | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/download/00000000-0000-0000-0000-000000000000/ | 404 |
      | GET | dashboard/ | 200 |

  @perfis_layouts_de_embalagem @perfil_coordenador_supervisao_nutricao
  Esquema do Cenario: Validar acesso de layouts de embalagem com perfil COORDENADOR_SUPERVISAO_NUTRICAO
    Quando executo "<metodo>" em layouts de embalagem na rota "<rota>" com perfil "COORDENADOR_SUPERVISAO_NUTRICAO"
    Entao layouts de embalagem retorna status <status>
    E layouts de embalagem valida o retorno para o perfil
    Exemplos:
      | metodo | rota | status |
      | GET | principal | 403 |
      | POST | principal | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PUT | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/ | 403 |
      | DELETE | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/codae-aprova-ou-solicita-correcao/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/fornecedor-realiza-correcao/ | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/download/00000000-0000-0000-0000-000000000000/ | 403 |
      | GET | dashboard/ | 403 |

  @perfis_layouts_de_embalagem @perfil_dilog_cronograma
  Esquema do Cenario: Validar acesso de layouts de embalagem com perfil DILOG_CRONOGRAMA
    Quando executo "<metodo>" em layouts de embalagem na rota "<rota>" com perfil "DILOG_CRONOGRAMA"
    Entao layouts de embalagem retorna status <status>
    E layouts de embalagem valida o retorno para o perfil
    Exemplos:
      | metodo | rota | status |
      | GET | principal | 200 |
      | POST | principal | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/ | 404 |
      | PUT | 00000000-0000-0000-0000-000000000000/ | 404 |
      | PATCH | 00000000-0000-0000-0000-000000000000/ | 404 |
      | DELETE | 00000000-0000-0000-0000-000000000000/ | 404 |
      | PATCH | 00000000-0000-0000-0000-000000000000/codae-aprova-ou-solicita-correcao/ | 404 |
      | PATCH | 00000000-0000-0000-0000-000000000000/fornecedor-realiza-correcao/ | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/download/00000000-0000-0000-0000-000000000000/ | 404 |
      | GET | dashboard/ | 200 |

  @perfis_layouts_de_embalagem @perfil_dilog_qualidade
  Esquema do Cenario: Validar acesso de layouts de embalagem com perfil DILOG_QUALIDADE
    Quando executo "<metodo>" em layouts de embalagem na rota "<rota>" com perfil "DILOG_QUALIDADE"
    Entao layouts de embalagem retorna status <status>
    E layouts de embalagem valida o retorno para o perfil
    Exemplos:
      | metodo | rota | status |
      | GET | principal | 200 |
      | POST | principal | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/ | 404 |
      | PUT | 00000000-0000-0000-0000-000000000000/ | 404 |
      | PATCH | 00000000-0000-0000-0000-000000000000/ | 404 |
      | DELETE | 00000000-0000-0000-0000-000000000000/ | 404 |
      | PATCH | 00000000-0000-0000-0000-000000000000/codae-aprova-ou-solicita-correcao/ | 404 |
      | PATCH | 00000000-0000-0000-0000-000000000000/fornecedor-realiza-correcao/ | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/download/00000000-0000-0000-0000-000000000000/ | 404 |
      | GET | dashboard/ | 200 |

  @perfis_layouts_de_embalagem @perfil_abastecimento
  Esquema do Cenario: Validar acesso de layouts de embalagem com perfil ABASTECIMENTO
    Quando executo "<metodo>" em layouts de embalagem na rota "<rota>" com perfil "ABASTECIMENTO"
    Entao layouts de embalagem retorna status <status>
    E layouts de embalagem valida o retorno para o perfil
    Exemplos:
      | metodo | rota | status |
      | GET | principal | 403 |
      | POST | principal | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PUT | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/ | 403 |
      | DELETE | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/codae-aprova-ou-solicita-correcao/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/fornecedor-realiza-correcao/ | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/download/00000000-0000-0000-0000-000000000000/ | 403 |
      | GET | dashboard/ | 403 |

  @perfis_layouts_de_embalagem @perfil_diretor_ue
  Esquema do Cenario: Validar acesso de layouts de embalagem com perfil DIRETOR_UE
    Quando executo "<metodo>" em layouts de embalagem na rota "<rota>" com perfil "DIRETOR_UE"
    Entao layouts de embalagem retorna status <status>
    E layouts de embalagem valida o retorno para o perfil
    Exemplos:
      | metodo | rota | status |
      | GET | principal | 403 |
      | POST | principal | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PUT | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/ | 403 |
      | DELETE | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/codae-aprova-ou-solicita-correcao/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/fornecedor-realiza-correcao/ | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/download/00000000-0000-0000-0000-000000000000/ | 403 |
      | GET | dashboard/ | 403 |

  @perfis_layouts_de_embalagem @perfil_codae
  Esquema do Cenario: Validar acesso de layouts de embalagem com perfil CODAE
    Quando executo "<metodo>" em layouts de embalagem na rota "<rota>" com perfil "CODAE"
    Entao layouts de embalagem retorna status <status>
    E layouts de embalagem valida o retorno para o perfil
    Exemplos:
      | metodo | rota | status |
      | GET | principal | 403 |
      | POST | principal | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PUT | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/ | 403 |
      | DELETE | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/codae-aprova-ou-solicita-correcao/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/fornecedor-realiza-correcao/ | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/download/00000000-0000-0000-0000-000000000000/ | 403 |
      | GET | dashboard/ | 403 |

  @perfis_layouts_de_embalagem @perfil_gpcodae
  Esquema do Cenario: Validar acesso de layouts de embalagem com perfil GPCODAE
    Quando executo "<metodo>" em layouts de embalagem na rota "<rota>" com perfil "GPCODAE"
    Entao layouts de embalagem retorna status <status>
    E layouts de embalagem valida o retorno para o perfil
    Exemplos:
      | metodo | rota | status |
      | GET | principal | 200 |
      | POST | principal | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/ | 404 |
      | PUT | 00000000-0000-0000-0000-000000000000/ | 404 |
      | PATCH | 00000000-0000-0000-0000-000000000000/ | 404 |
      | DELETE | 00000000-0000-0000-0000-000000000000/ | 404 |
      | PATCH | 00000000-0000-0000-0000-000000000000/codae-aprova-ou-solicita-correcao/ | 404 |
      | PATCH | 00000000-0000-0000-0000-000000000000/fornecedor-realiza-correcao/ | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/download/00000000-0000-0000-0000-000000000000/ | 404 |
      | GET | dashboard/ | 200 |

  @perfis_layouts_de_embalagem @perfil_dre
  Esquema do Cenario: Validar acesso de layouts de embalagem com perfil DRE
    Quando executo "<metodo>" em layouts de embalagem na rota "<rota>" com perfil "DRE"
    Entao layouts de embalagem retorna status <status>
    E layouts de embalagem valida o retorno para o perfil
    Exemplos:
      | metodo | rota | status |
      | GET | principal | 403 |
      | POST | principal | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PUT | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/ | 403 |
      | DELETE | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/codae-aprova-ou-solicita-correcao/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/fornecedor-realiza-correcao/ | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/download/00000000-0000-0000-0000-000000000000/ | 403 |
      | GET | dashboard/ | 403 |

  @perfis_layouts_de_embalagem @perfil_classificacoes_dieta
  Esquema do Cenario: Validar acesso de layouts de embalagem com perfil CLASSIFICACOES_DIETA
    Quando executo "<metodo>" em layouts de embalagem na rota "<rota>" com perfil "CLASSIFICACOES_DIETA"
    Entao layouts de embalagem retorna status <status>
    E layouts de embalagem valida o retorno para o perfil
    Exemplos:
      | metodo | rota | status |
      | GET | principal | 403 |
      | POST | principal | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PUT | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/ | 403 |
      | DELETE | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/codae-aprova-ou-solicita-correcao/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/fornecedor-realiza-correcao/ | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/download/00000000-0000-0000-0000-000000000000/ | 403 |
      | GET | dashboard/ | 403 |

  @perfis_layouts_de_embalagem @perfil_usuario_escola_cei_admin
  Esquema do Cenario: Validar acesso de layouts de embalagem com perfil USUARIO_ESCOLA_CEI_ADMIN
    Quando executo "<metodo>" em layouts de embalagem na rota "<rota>" com perfil "USUARIO_ESCOLA_CEI_ADMIN"
    Entao layouts de embalagem retorna status <status>
    E layouts de embalagem valida o retorno para o perfil
    Exemplos:
      | metodo | rota | status |
      | GET | principal | 403 |
      | POST | principal | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PUT | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/ | 403 |
      | DELETE | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/codae-aprova-ou-solicita-correcao/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/fornecedor-realiza-correcao/ | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/download/00000000-0000-0000-0000-000000000000/ | 403 |
      | GET | dashboard/ | 403 |

  @perfis_layouts_de_embalagem @perfil_medicao
  Esquema do Cenario: Validar acesso de layouts de embalagem com perfil MEDICAO
    Quando executo "<metodo>" em layouts de embalagem na rota "<rota>" com perfil "MEDICAO"
    Entao layouts de embalagem retorna status <status>
    E layouts de embalagem valida o retorno para o perfil
    Exemplos:
      | metodo | rota | status |
      | GET | principal | 403 |
      | POST | principal | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PUT | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/ | 403 |
      | DELETE | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/codae-aprova-ou-solicita-correcao/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/fornecedor-realiza-correcao/ | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/download/00000000-0000-0000-0000-000000000000/ | 403 |
      | GET | dashboard/ | 403 |

  @perfis_layouts_de_embalagem @perfil_distribuidor
  Esquema do Cenario: Validar acesso de layouts de embalagem com perfil DISTRIBUIDOR
    Quando executo "<metodo>" em layouts de embalagem na rota "<rota>" com perfil "DISTRIBUIDOR"
    Entao layouts de embalagem retorna status <status>
    E layouts de embalagem valida o retorno para o perfil
    Exemplos:
      | metodo | rota | status |
      | GET | principal | 403 |
      | POST | principal | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PUT | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/ | 403 |
      | DELETE | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/codae-aprova-ou-solicita-correcao/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/fornecedor-realiza-correcao/ | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/download/00000000-0000-0000-0000-000000000000/ | 403 |
      | GET | dashboard/ | 403 |

  @perfis_layouts_de_embalagem @perfil_emef
  Esquema do Cenario: Validar acesso de layouts de embalagem com perfil EMEF
    Quando executo "<metodo>" em layouts de embalagem na rota "<rota>" com perfil "EMEF"
    Entao layouts de embalagem retorna status <status>
    E layouts de embalagem valida o retorno para o perfil
    Exemplos:
      | metodo | rota | status |
      | GET | principal | 403 |
      | POST | principal | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PUT | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/ | 403 |
      | DELETE | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/codae-aprova-ou-solicita-correcao/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/fornecedor-realiza-correcao/ | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/download/00000000-0000-0000-0000-000000000000/ | 403 |
      | GET | dashboard/ | 403 |

  @perfis_layouts_de_embalagem @perfil_cemei
  Esquema do Cenario: Validar acesso de layouts de embalagem com perfil CEMEI
    Quando executo "<metodo>" em layouts de embalagem na rota "<rota>" com perfil "CEMEI"
    Entao layouts de embalagem retorna status <status>
    E layouts de embalagem valida o retorno para o perfil
    Exemplos:
      | metodo | rota | status |
      | GET | principal | 403 |
      | POST | principal | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PUT | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/ | 403 |
      | DELETE | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/codae-aprova-ou-solicita-correcao/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/fornecedor-realiza-correcao/ | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/download/00000000-0000-0000-0000-000000000000/ | 403 |
      | GET | dashboard/ | 403 |

  @perfis_layouts_de_embalagem @perfil_cei
  Esquema do Cenario: Validar acesso de layouts de embalagem com perfil CEI
    Quando executo "<metodo>" em layouts de embalagem na rota "<rota>" com perfil "CEI"
    Entao layouts de embalagem retorna status <status>
    E layouts de embalagem valida o retorno para o perfil
    Exemplos:
      | metodo | rota | status |
      | GET | principal | 403 |
      | POST | principal | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PUT | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/ | 403 |
      | DELETE | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/codae-aprova-ou-solicita-correcao/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/fornecedor-realiza-correcao/ | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/download/00000000-0000-0000-0000-000000000000/ | 403 |
      | GET | dashboard/ | 403 |

  @perfis_layouts_de_embalagem @perfil_cci
  Esquema do Cenario: Validar acesso de layouts de embalagem com perfil CCI
    Quando executo "<metodo>" em layouts de embalagem na rota "<rota>" com perfil "CCI"
    Entao layouts de embalagem retorna status <status>
    E layouts de embalagem valida o retorno para o perfil
    Exemplos:
      | metodo | rota | status |
      | GET | principal | 403 |
      | POST | principal | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PUT | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/ | 403 |
      | DELETE | 00000000-0000-0000-0000-000000000000/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/codae-aprova-ou-solicita-correcao/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/fornecedor-realiza-correcao/ | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/download/00000000-0000-0000-0000-000000000000/ | 403 |
      | GET | dashboard/ | 403 |

  @perfis_layouts_de_embalagem @perfil_dilog_diretoria
  Esquema do Cenario: Validar acesso de layouts de embalagem com perfil DILOG_DIRETORIA
    Quando executo "<metodo>" em layouts de embalagem na rota "<rota>" com perfil "DILOG_DIRETORIA"
    Entao layouts de embalagem retorna status <status>
    E layouts de embalagem valida o retorno para o perfil
    Exemplos:
      | metodo | rota | status |
      | GET | principal | 200 |
      | POST | principal | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/ | 404 |
      | PUT | 00000000-0000-0000-0000-000000000000/ | 404 |
      | PATCH | 00000000-0000-0000-0000-000000000000/ | 404 |
      | DELETE | 00000000-0000-0000-0000-000000000000/ | 404 |
      | PATCH | 00000000-0000-0000-0000-000000000000/codae-aprova-ou-solicita-correcao/ | 404 |
      | PATCH | 00000000-0000-0000-0000-000000000000/fornecedor-realiza-correcao/ | 403 |
      | GET | 00000000-0000-0000-0000-000000000000/download/00000000-0000-0000-0000-000000000000/ | 404 |
      | GET | dashboard/ | 200 |

  # Vinculo ADMINISTRADOR_EMPRESA com tipo_servico FORNECEDOR no QA.
  @perfis_layouts_de_embalagem @perfil_administrador_empresa
  Esquema do Cenario: Validar acesso de layouts de embalagem com perfil ADMINISTRADOR_EMPRESA
    Quando executo "<metodo>" em layouts de embalagem na rota "<rota>" com perfil "ADMINISTRADOR_EMPRESA"
    Entao layouts de embalagem retorna status <status>
    E layouts de embalagem valida o retorno para o perfil
    Exemplos:
      | metodo | rota | status |
      | GET | principal | 200 |
      | POST | principal | 400 |
      | GET | 00000000-0000-0000-0000-000000000000/ | 404 |
      | PUT | 00000000-0000-0000-0000-000000000000/ | 404 |
      | PATCH | 00000000-0000-0000-0000-000000000000/ | 404 |
      | DELETE | 00000000-0000-0000-0000-000000000000/ | 404 |
      | PATCH | 00000000-0000-0000-0000-000000000000/codae-aprova-ou-solicita-correcao/ | 403 |
      | PATCH | 00000000-0000-0000-0000-000000000000/fornecedor-realiza-correcao/ | 404 |
      | GET | 00000000-0000-0000-0000-000000000000/download/00000000-0000-0000-0000-000000000000/ | 404 |
      | GET | dashboard/ | 403 |

  @autenticacao_layouts_de_embalagem
  Esquema do Cenario: Exigir autenticacao nas rotas de layouts de embalagem
    Quando executo "<metodo>" em layouts de embalagem na rota "<rota>" com acesso "<acesso>"
    Entao layouts de embalagem retorna status 401
    Exemplos:
      | metodo | rota | acesso |
      | GET | principal | ausente |
      | POST | principal | ausente |
      | GET | 00000000-0000-0000-0000-000000000000/ | ausente |
      | PUT | 00000000-0000-0000-0000-000000000000/ | ausente |
      | PATCH | 00000000-0000-0000-0000-000000000000/ | ausente |
      | DELETE | 00000000-0000-0000-0000-000000000000/ | ausente |
      | PATCH | 00000000-0000-0000-0000-000000000000/codae-aprova-ou-solicita-correcao/ | ausente |
      | PATCH | 00000000-0000-0000-0000-000000000000/fornecedor-realiza-correcao/ | ausente |
      | GET | 00000000-0000-0000-0000-000000000000/download/00000000-0000-0000-0000-000000000000/ | ausente |
      | GET | dashboard/ | ausente |
      | GET | principal | invalido |
      | POST | principal | invalido |
      | GET | 00000000-0000-0000-0000-000000000000/ | invalido |
      | PUT | 00000000-0000-0000-0000-000000000000/ | invalido |
      | PATCH | 00000000-0000-0000-0000-000000000000/ | invalido |
      | DELETE | 00000000-0000-0000-0000-000000000000/ | invalido |
      | PATCH | 00000000-0000-0000-0000-000000000000/codae-aprova-ou-solicita-correcao/ | invalido |
      | PATCH | 00000000-0000-0000-0000-000000000000/fornecedor-realiza-correcao/ | invalido |
      | GET | 00000000-0000-0000-0000-000000000000/download/00000000-0000-0000-0000-000000000000/ | invalido |
      | GET | dashboard/ | invalido |

  @funcionais_layouts_de_embalagem @perfil_dilog_qualidade
  Cenario: Consultar detalhe de layout existente
    Quando consulto detalhe de layout de embalagem existente com perfil "DILOG_QUALIDADE"
    Entao layouts de embalagem retorna status 200
    E o detalhe do layout de embalagem corresponde a listagem

  @funcionais_layouts_de_embalagem @perfil_dilog_qualidade
  Esquema do Cenario: Consultar layouts sem correspondencia nos filtros
    Quando filtro layouts de embalagem por "<campo>" igual a "CYPRESS_LAYOUT_SEM_CORRESPONDENCIA_987654321" com perfil "DILOG_QUALIDADE"
    Entao layouts de embalagem retorna status 200
    E o filtro de layouts de embalagem retorna lista vazia
    Exemplos:
      | campo |
      | numero_ficha_tecnica |
      | nome_produto |
      | nome_fornecedor |
      | pregao_chamada_publica |
      | numero_cronograma |

  @funcionais_layouts_de_embalagem @perfil_dilog_qualidade
  Cenario: Rejeitar filtro de status invalido
    Quando filtro layouts de embalagem por "status" igual a "STATUS_INEXISTENTE" com perfil "DILOG_QUALIDADE"
    Entao layouts de embalagem retorna status 400
    E layouts de embalagem informa status de filtro invalido

  @funcionais_layouts_de_embalagem @perfil_dilog_qualidade
  Cenario: Consultar pagina de layouts inexistente
    Quando filtro layouts de embalagem por "page" igual a "999999999" com perfil "DILOG_QUALIDADE"
    Entao layouts de embalagem retorna status 404

  @funcionais_layouts_de_embalagem @perfil_dilog_qualidade
  Cenario: Consultar ver mais do dashboard por status
    Quando consulto ver mais do dashboard de layouts com perfil "DILOG_QUALIDADE"
    Entao layouts de embalagem retorna status 200
    E o dashboard de layouts retorna o status solicitado
