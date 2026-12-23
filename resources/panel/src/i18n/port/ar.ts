import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, for the keys
 * the contract README's "The frontend's own words" lists, where the PHP
 * package names its commands, its configuration and Laravel (PANEL.md,
 * "What differs from PHP").
 */
const port: Partial<Messages> = {
  'edge.unreadable': 'تتعذّر قراءة حالة المزامنة. شغّل الأمر "shieldon migrate".',
  'secret.hintConfig': 'مصدره الإعدادات المُمرَّرة في الشيفرة (static_settings)، ولا يُحفظ هنا. أي قيمة تُدخلها هنا تُحفظ مشفَّرة ولا تُعرض مرة أخرى أبدًا.',
  'logo.configured': 'مضبوط في panel.logo_url',
  'system.intro': 'كيف أُعِدّ هذا التثبيت وهل هو سليم، دون فتح الإعدادات أو تشغيل أي أمر. للقراءة فقط: لا شيء في هذه الصفحة يغيّر أي إعداد.',
  'system.healthIntro': 'فحوصات السلامة، تُشغَّل في كل مرة تُحمَّل فيها هذه الصفحة، دون أي اتصالات بالشبكة.',
  'system.healthNetworkIntro': 'فحوصات السلامة عبر الشبكة: طُلبت من كل جدار حماية حافة قائمته.',
  'system.envVar': 'البيئة:',
  'system.storageIntro': 'تُحفظ العدّادات قصيرة الأجل في مخزن العدّادات (counters.driver)؛ أما القواعد وسجل جدار الحماية والإعدادات ففي قاعدة البيانات (database.driver). إعادة العدّادات إلى الصفر لا ترفع أي حظر.',
  'system.storage.settings.what': 'ما تم تغييره في صفحة الإعدادات، متقدّمًا على الإعدادات المُمرَّرة في الشيفرة (static_settings).',
  'system.storage.status.per_request': 'هذه العملية فقط',
  'system.storage.hint.per_request': 'يُحفظ في ذاكرة هذه العملية ({driver}): يضيع عند انتهائها، وتحتفظ كل عملية عاملة بنسختها الخاصة. اضبط database.driver على sqlite لخادم واحد، أو على mysql أو pgsql لعدة خوادم.',
  'system.row.php': 'Python',
  'system.row.laravel': 'واجهة الخادم',
  'system.row.app_key': 'المفتاح السري للوحة',
  'blocklist.keepBanNote': 'عندئذٍ تُحفظ never_block في قاعدة البيانات بالقائمة السارية كاملةً، لذا لن يسري أي تغيير لاحق في static_settings إلا بعد الضغط على «استخدام قيمة ملف الإعداد» في صفحة جدران حماية الحافة.',
  'ranges.manualList': 'ينشر {edge} قائمته على عنوان جديد كل أسبوع: نزّل أحدث قائمة وأضف نطاقاتها أدناه.',
  'components.how.config': 'تحدّد المراحل المُمرَّرة إلى build(stages=...) الترتيب الافتراضي وتعمل مفعَّلة (ويمكن لـ pipeline.enabled وpipeline.disabled في static_settings تفعيل مراحل أو تعطيلها)؛ وما تحفظه هنا يتقدّم على ذلك مرحلةً مرحلة، والزر «العودة إلى ملف الإعداد» يتجاهله. تسري التغييرات بدءًا من الطلب التالي، ويُرفض أي ترتيب فيه خطأ.',
  'components.fromConfig': 'الترتيب هو المُمرَّر إلى build(stages=...) إلى أن تحفظ ترتيبًا هنا.',
  'components.resetConfirm': 'هل تريد تجاهل الترتيب وحالات التفعيل المحفوظة هنا؟ بدءًا من الطلب التالي يعود الترتيب المُمرَّر إلى build(stages=...)، وتأتي حالات التفعيل من تلك القائمة ومن static_settings.',
  'components.resetDone': 'تعود سلسلة الفحص إلى الترتيب المُمرَّر إلى build(stages=...)، بدءًا من الطلب التالي.',
  'probes.intro': 'المجموعات وأنماطها مضمَّنة في Shieldon، ويمكن لـ static_settings استبدالها (probes.catalogue) أو الإضافة إليها (probes.extra). عطّل المجموعات وأضف أنماطك واستثناءاتك من الخيارات أعلاه؛ وأي مجموعة يضيفها إصدار لاحق تكون مفعَّلة. المسار الذي يجيب عنه تطبيقك يتغلّب على النمط، لكن تطبيق الصفحة الواحدة أو المسار الشامل (catch-all) يجيب عن كل المسارات: أدرِج المسارات التي يخدمها فعلًا ضمن الاستثناءات.',
  'help.edge.providers.google.credentials': 'مفتاح JSON لحساب خدمة لا يملك إلا networksecurity.addressGroups.get و‎.update وnetworksecurity.operations.get. لا يمكن تحديد مسار ملف المفتاح إلا في static_settings.',
  // The contract's 1.3.0 list (README, "The frontend's own words").
  'edgePage.intro': 'أرسِل عمليات الحظر الدائم إلى Cloudflare أو AWS WAF أو Google Cloud Armor أو Azure WAF. القيمة المحفوظة هنا تحلّ محلّ القيمة الموجودة في static_settings بدءًا من المزامنة التالية، والزر «استخدام قيمة ملف الإعداد» يعيدها.',
  'edgePage.proxyNone': 'لا شيء: يحدّد VisitorFactory المُمرَّر إلى البرمجية الوسيطة عنوان IP للعميل.',
  'edgePage.proxyHint': 'يُضبط في الشيفرة (build(trusted_edge=...)‎، الذي تُمرَّر دالته Setup.visitors()‎ إلى البرمجية الوسيطة) وليس هنا: فالقيمة الخاطئة تجعل عنوان الحافة عنوانًا لكل زائر.',
  'settings.intro': 'تسري التغييرات بدءًا من الطلب التالي. القيمة التي تغيّرها هنا تحلّ محلّ القيمة الموجودة في static_settings، والزر «استخدام قيمة ملف الإعداد» يعيدها.',
  'components.stored': 'محفوظ هنا ومتقدّم على القيم الافتراضية في الشيفرة: الترتيب إن تغيّر عمّا مُرِّر إلى build(stages=...)، وحالات التفعيل المعلَّمة بـ «مضبوط هنا». أما الباقي فيتبع ملف الإعداد.',
  'stage.rule_list.description': 'يطبّق السماح والحظر من صفحة القواعد ومن BanIp وAllowIp في الشيفرة، والحظر المؤقت للزوار الذين طُلب منهم التحقق. العنوان المسموح به يتخطّى كل المكونات اللاحقة؛ أما المحظور مؤقتًا فيُطلب منه التحقق إلى أن ينتهي الحظر أو يجتاز CAPTCHA. استعلام واحد في قاعدة البيانات لكل طلب.',
  'stage.honeypot.description': 'يحظر العميل الذي يطلب أحد عناوين URL الخادعة التي يخفيها بناء الواجهة الأمامية في نصوصه البرمجية (يُنشئها TrapGenerator ويكتبها TrapFile)، أيًّا كانت طريقة الطلب. لا يتبعها أي إنسان: لا تطلبها إلا الماسحات والروبوتات التي تستخرج عناوين URL من النصوص البرمجية. يُرفض الطلب ويُحظر العنوان، ليوم واحد افتراضيًا. أما طلب المتصفح المُرسَل لموقع آخر، كصورة في صفحة شخص آخر، فيُرفض دون حظر ما لم تفعّل ذلك، لذا لا يستطيع أحد افتراضيًا التسبّب في حظر زوارك بتضمين فخ. أبقِه أسفل قائمة السماح لعناوين IP والقواعد المحفوظة والزواحف الموثوقة، فهي تتيح لزوارها تخطّيه؛ والعميل الذي يدّعي أنه زاحف ولم يمكن التحقق منه يُحظر 10 دقائق على الأكثر. لا يفعل شيئًا إلى أن يوجد ملف الفخ. يُفحص في الذاكرة.',
  'stage.header.description': 'يرفض الطلب في حالتين: إذا احتوت ترويسة مذكورة في rules.header.deny ‏(static_settings) على إحدى سلاسلها النصية، أو إذا كانت ترويسة من قائمة الترويسات المطلوبة مفقودة أو فارغة. تُقارن أسماء الترويسات والسلاسل النصية دون مراعاة حالة الأحرف، وتطابق السلسلة أي موضع في القيمة بوصفها نصًا عاديًا لا تعبيرًا نمطيًا. القائمتان فارغتان افتراضيًا، لذا لا يرفض شيئًا إلى أن تملأ إحداهما. يُفحص في الذاكرة.',
  'stage.cookie.description': 'يطلب التحقق من العملاء الذين يواصلون طلب الصفحات دون ملف تعريف الارتباط الذي يضبطه نص برمجي في المتصفح. يتطلب وضع CookieFilter.script()‎ في القالب، وإلا فسيُطلب التحقق من كل زائر بعد بضعة طلبات.',
  'stage.multi_session.description': 'يطلب التحقق من العميل الذي يفتح جلسات أكثر من المسموح، كما تفعل الروبوتات التي تتخلّص من ملفات تعريف الارتباط. يتطلب تمرير دالة session_id تقرأ معرّف الجلسة إلى البرمجية الوسيطة لـ Shieldon؛ والأشخاص الذين يتشاركون عنوانًا واحدًا يتشاركون الحد.',
  'help.edge.sync_on_change': 'وإلا فلن يرسل التغييرات إلا الأمر المجدول shieldon edge-sync.',
  'system.storage.custom': 'مخزن خاص بالتطبيق، مُمرَّر بدلًا من مخزن Shieldon:',
  'system.storage.hint.undefined': 'المخزن أو الاتصال غير مضبوط في الإعداد (database.driver، counters.driver)؛ وتوضّح فحوصات السلامة أدناه المزيد.',
  'apiDocs.mcp.limit.never_block': 'عناوين الخادم نفسه (edge.never_block)؛',
  'system.configCached': 'يُقرأ الإعداد (ShieldonConfig ومتغيرات SHIELDON_ الخاصة به) عند بدء العملية، لذا لا يسري أي تغيير إلا بعد إعادة التشغيل.',
  'system.routesCached': 'تُضبط مسارات لوحة التحكم عند بدء العملية، لذا لا يسري تفعيل لوحة التحكم أو تعطيلها إلا بعد إعادة التشغيل.',
  'mcp.status.not_routed': 'غير متاح بعد في إصدار Python',
  'mcp.disabledHint': 'لا يتضمّن إصدار Python خادم MCP بعد: سيُضاف في إصدار لاحق.',
  'mcp.notInstalledHint': 'لا يتضمّن إصدار Python خادم MCP بعد: سيُضاف في إصدار لاحق.',
  'mcp.notRoutedHint': 'لا يتضمّن إصدار Python خادم MCP بعد: سيُضاف في إصدار لاحق.',
  'mcp.install': 'خادم MCP: غير متاح بعد في إصدار Python',
  'system.hint.restNotRouted': 'لا يقدّم إصدار Python واجهة REST API بعد: ستُضاف في إصدار لاحق.',
  'system.state.not_routed': 'غير متاح بعد في إصدار Python',
  'system.state.auth_mode.gate': 'مستخدمو التطبيق (غير متاح بعد في إصدار Python)',
  'system.row.mcp_package': 'دعم MCP مثبَّت',
  'apiDocs.status.not_routed': 'غير متاح بعد في إصدار Python',
  'apiDocs.disabledHint': 'لا يقدّم إصدار Python واجهة REST API بعد. هذا ما ستقدّمه عند إضافتها.',
  'apiDocs.notRoutedHint': 'لا يقدّم إصدار Python واجهة REST API بعد: ستُضاف في إصدار لاحق.',
  'apiDocs.mcp.noSchemas': 'لا يتضمّن إصدار Python خادم MCP بعد، لذا تُعرض الأدوات دون معاملاتها.',
};

export default port;
