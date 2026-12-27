"""Build fixtures/madison-drafted-comments-left.pdf: the drafted Madison sheets with the reviewer's 12 comments still on them,
the way many revised PDFs come back. The drawing is not touched, so the answers are the same as for madison-drafted.pdf."""
import os
import pymupdf as fz

F = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixtures', '')
markup, drafted = fz.open(F + 'madison-markup.pdf'), fz.open(F + 'madison-drafted.pdf')
n = 0
for src, page in zip(markup, drafted):
    for a in src.annots() or []:
        assert a.type[1] == 'Square', a.type
        b = page.add_rect_annot(a.rect)
        b.set_colors(stroke=a.colors['stroke']); b.set_border(width=a.border['width'])
        b.set_info(content=a.info['content'], title=a.info['title']); b.update()
        b.set_rect(a.rect); n += 1
drafted.save(F + 'madison-drafted-comments-left.pdf', garbage=3, deflate=True)
print('comments copied:', n)
