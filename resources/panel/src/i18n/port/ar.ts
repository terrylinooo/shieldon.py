import type { Messages } from '../en';

/**
 * shieldon.py: this port's words over the copied dictionary, on the pages
 * it serves (PANEL.md, "What differs from PHP"). The PHP package names
 * php artisan, .env, config/shieldon.php and Laravel here.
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
  'ranges.manualList': 'ينشر {edge} قائمته على عنوان جديد كل أسبوع: حدّثها بالأمر EdgeRanges.write()، أو عدّلها أدناه.',
  'components.how.config': 'يحدّد static_settings الترتيب وحالة التفعيل؛ وما تحفظه هنا يتقدّم عليه مرحلةً مرحلة، والزر «العودة إلى ملف الإعداد» يتجاهله. تسري التغييرات بدءًا من الطلب التالي، ويُرفض أي ترتيب فيه خطأ.',
  'components.fromConfig': 'الترتيب هو المحدَّد في static_settings إلى أن تحفظ ترتيبًا هنا.',
  'components.resetConfirm': 'هل تريد تجاهل الترتيب وحالات التفعيل المحفوظة هنا؟ سيعود static_settings إلى تحديدها بدءًا من الطلب التالي.',
  'components.resetDone': 'تتبع سلسلة الفحص static_settings مجددًا، بدءًا من الطلب التالي.',
  'probes.intro': 'المجموعات وأنماطها مضمَّنة في Shieldon، ويمكن لـ static_settings استبدالها (probes.catalogue) أو الإضافة إليها (probes.extra). عطّل المجموعات وأضف أنماطك واستثناءاتك من الخيارات أعلاه؛ وأي مجموعة يضيفها إصدار لاحق تكون مفعَّلة. المسار الذي يجيب عنه تطبيقك يتغلّب على النمط، لكن تطبيق الصفحة الواحدة أو المسار الشامل (catch-all) يجيب عن كل المسارات: أدرِج المسارات التي يخدمها فعلًا ضمن الاستثناءات.',
  'help.edge.providers.google.credentials': 'مفتاح JSON لحساب خدمة لا يملك إلا networksecurity.addressGroups.get و‎.update وnetworksecurity.operations.get. لا يمكن تحديد مسار ملف المفتاح إلا في static_settings.',
};

export default port;
