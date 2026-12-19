const placeId = window.location.pathname.split('/').filter(Boolean).pop();
const fallbackImage = '/14.webp';

fetch(`/api/place/${encodeURIComponent(placeId)}`)
    .then(response => {
        if (!response.ok) throw new Error('Место не найдено');
        return response.json();
    })
    .then(renderPlace)
    .catch(error => {
        document.getElementById('place-error').textContent = error.message;
        document.getElementById('place-error').hidden = false;
    });

function renderPlace(place) {
    document.title = `${place.name} — Вдвоём`;
    document.getElementById('place-name').textContent = place.name;
    document.getElementById('place-type').textContent = place.type || 'Место';
    document.getElementById('place-address').textContent = place.address || place.name + ', Москва';
    document.getElementById('place-description').textContent = place.note || 'Информация о месте уточняется.';
    document.getElementById('place-price').textContent = place.avg_check_2 === 0 ? 'Бесплатно' : place.avg_check_2 ? `~${place.avg_check_2} ₽` : 'Не указано';
    document.getElementById('place-duration').textContent = place.duration ? `~${place.duration} мин` : 'Не указано';
    document.getElementById('place-moods').textContent = (place.moods || []).join(', ') || 'Не указано';

    const image = document.getElementById('place-image');
    image.src = place.pic==null?fallbackImage:'/'+place.pic+(place.pic>=20?'.jpg':'.webp');
    image.alt = place.name;

    document.getElementById('place-rating').textContent = place.rating ? `★ ${place.rating}` : 'Рейтинг уточняется';
    document.getElementById('place-maps').href = place.url;
    if (place.official_url) {
        const official = document.getElementById('place-official');
        official.href = place.official_url;
        official.hidden = false;
    }

    document.getElementById('place-review-text').textContent =
        place.review || 'Актуальный отзыв и рейтинг лучше сверить непосредственно перед посещением.';
    document.getElementById('place-review-source').textContent =
        place.review_source ? `Источник для проверки: ${place.review_source}.` : 'Рейтинг и отзыв требуют актуальной проверки на карте площадки.';
}
