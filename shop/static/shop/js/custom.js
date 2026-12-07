
// Product gallery: highlight the selected thumbnail
$(function () {
    $('.product-links-wap .product-thumb').click(function () {
        $('.product-links-wap .product-thumb').removeClass('active');
        $(this).addClass('active');
    });
});
